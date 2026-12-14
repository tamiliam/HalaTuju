"""Which codes can a function RETURN, and which module does each one come from (TD-660).

`returned_codes(consent_blockers)` starts at the function's return values and follows only what feeds them:
a local name to every value it is given and everything appended to it, a call to what that function returns, a
constant to its live value. It does not follow a call whose result only decides a branch, so the verdict engine
stays out. Both sides of a branch count.

A step it cannot read RAISES `GateWalkError`, never a silent skip: an unread step could hide a code. When that
happens, write the product line plainly or teach this file the new shape; do not make it skip.
Not seen: a product list changed from outside the functions that feed the answer.
"""
import ast
import contextvars
import importlib
import inspect
import re
import sys

#: Calls that hand back the items of their first argument.
_SAME_ITEMS = ('list', 'tuple', 'set', 'frozenset', 'sorted', 'reversed', 'dict', 'dict.fromkeys')
#: Calls a list of codes may be passed to: they cannot change it.
_READ_ONLY_CALLS = _SAME_ITEMS + ('len', 'any', 'all', 'bool', 'str', 'isinstance')
_ADDS = ('append', 'add', 'extend', 'update', 'insert')
#: Methods that put nothing in.
_READ_ONLY_METHODS = ('get', 'keys', 'values', 'items', 'index', 'count', 'copy', 'partition', 'split',
                      'startswith', 'endswith', 'remove', 'discard', 'pop', 'clear', 'sort', 'reverse')
#: The path step "any value of this mapping" (`_CODE.get(...)`).
_ANY = '*'


class GateWalkError(AssertionError):
    """A returned value the walk cannot read."""


class _Function:
    """One function of the product: its tree, its module, and the parent of every node."""

    def __init__(self, func):
        func = inspect.unwrap(func)
        self.module, self.name = sys.modules[func.__module__], func.__name__
        found = [n for n in ast.parse(inspect.getsource(self.module)).body
                 if isinstance(n, ast.FunctionDef) and n.name == self.name]
        if len(found) != 1:
            raise GateWalkError(f'{self.module.__name__}.{self.name}: not one plain top-level function')
        self.node = found[0]
        for d in self.node.decorator_list:
            if ast.unparse(d) not in ('contextmanager', 'contextlib.contextmanager'):
                self.refuse(d, 'a decorator that may change the answer')
        self.nodes = list(ast.walk(self.node))
        self.parent = {child: n for n in self.nodes for child in ast.iter_child_nodes(n)}
        a = self.node.args
        self.params = [p.arg for p in (*a.posonlyargs, *a.args)]
        self.all_params = {p.arg for p in (*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg) if p}
        self.given = {n.id for n in self.nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        self.inner = {n.name for n in self.nodes[1:] if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def refuse(self, node, why):
        raise GateWalkError(f'{self.module.__name__}.{self.name}, line {node.lineno}: `{ast.unparse(node)}`: {why}. '
                            'The walk cannot tell which codes this gives (see gate_code_walk.py).')

    def answers(self):
        """Every returned or yielded expression of the function itself, not of a function inside it."""
        for n in self.nodes:
            if isinstance(n, (ast.Return, ast.Yield, ast.YieldFrom)) and n.value is not None:
                up = self.parent[n]
                while not isinstance(up, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    up = self.parent[up]
                if up is self.node:
                    yield n.value

    def live(self, expr):
        """The live object a non-local name stands for: an import inside the function, or the module's own."""
        if isinstance(expr, ast.Attribute):
            owner = self.live(expr.value)
            if inspect.ismodule(owner) and hasattr(owner, expr.attr):
                return getattr(owner, expr.attr)
        elif isinstance(expr, ast.Name) and expr.id not in self.all_params | self.given | self.inner:
            for n in self.nodes:
                for alias in n.names if isinstance(n, ast.ImportFrom) else ():
                    if (alias.asname or alias.name) == expr.id:
                        home = importlib.import_module('.' * n.level + (n.module or ''), self.module.__package__)
                        return getattr(home, alias.name)
            if hasattr(self.module, expr.id):
                return getattr(self.module, expr.id)
        self.refuse(expr, 'a name it cannot find')


class _Walk:
    def __init__(self):
        self.codes, self.seen = {}, set()

    def once(self, *key):
        new = key not in self.seen
        self.seen.add(key)
        return new

    def function(self, func, path=()):
        f = _Function(func)
        if self.once('function', f.module.__name__, f.name, path):
            answers = list(f.answers())
            if not answers:
                f.refuse(f.node.body[0], 'a function that returns nothing')
            for value in answers:
                self.expr(f, value, path)

    def constant(self, f, node, value, path=()):
        """A live value: None, a code, or a collection of them."""
        if value is None:
            return
        if path and isinstance(value, dict) and (path[0] == _ANY or path[0] in value):
            for v in value.values() if path[0] == _ANY else (value[path[0]],):
                self.constant(f, node, v, path[1:])
        elif path and isinstance(value, (tuple, list)) and isinstance(path[0], int):
            self.constant(f, node, value[path[0]], path[1:])
        elif not path and isinstance(value, (tuple, list, set, frozenset)):
            for v in value:
                self.constant(f, node, v)
        elif not path and isinstance(value, str) and re.fullmatch(r'[a-z][a-z0-9_]*(:.*)?', value):
            self.codes.setdefault(value.partition(':')[0], set()).add(f.module.__name__)
        else:
            f.refuse(node, f'a value that is not a code ({type(value).__name__})')

    def expr(self, f, e, path=()):
        """Every code the expression can hold; `path` is what is picked out of it (`['codes']`, `[1]`)."""
        if isinstance(e, ast.Constant):
            self.constant(f, e, e.value, path)
        elif isinstance(e, ast.IfExp):
            self.each(f, (e.body, e.orelse), path)
        elif isinstance(e, ast.BoolOp):
            self.each(f, e.values, path)
        elif isinstance(e, ast.BinOp) and isinstance(e.op, (ast.Add, ast.BitOr)) and not path:
            self.each(f, (e.left, e.right))
        elif isinstance(e, (ast.Starred, ast.NamedExpr)):
            self.expr(f, e.value, path)
        elif isinstance(e, (ast.List, ast.Tuple, ast.Set)) and not path:
            self.each(f, e.elts)
        elif isinstance(e, (ast.List, ast.Tuple)) and isinstance(path[0], int) and not any(
                isinstance(x, ast.Starred) for x in e.elts):
            self.expr(f, e.elts[path[0]], path[1:])
        elif isinstance(e, ast.Dict) and path and all(isinstance(k, ast.Constant) for k in e.keys):
            picked = [v for k, v in zip(e.keys, e.values) if path[0] in (_ANY, k.value)]
            self.each(f, picked or f.refuse(e, f'no {path[0]!r} in it'), path[1:])
        elif isinstance(e, (ast.ListComp, ast.SetComp, ast.GeneratorExp)) and not path:
            self.expr(f, e.elt)
        elif isinstance(e, ast.JoinedStr) and not path and isinstance(e.values[0], ast.Constant) \
                and ':' in e.values[0].value:
            self.constant(f, e, e.values[0].value)
        elif isinstance(e, ast.Subscript) and isinstance(e.slice, ast.Constant):
            self.expr(f, e.value, (e.slice.value, *path))
        elif isinstance(e, ast.Name) and e.id in f.all_params:
            f.refuse(e, 'a code that comes in as an argument')
        elif isinstance(e, ast.Name) and e.id in f.given:
            self.local(f, e.id, path)
        elif isinstance(e, (ast.Name, ast.Attribute)):
            self.constant(f, e, f.live(e), path)
        elif isinstance(e, ast.Call):
            self.call(f, e, path)
        else:
            f.refuse(e, 'a shape it does not know')

    def each(self, f, exprs, path=()):
        for x in exprs:
            self.expr(f, x, path)

    def call(self, f, e, path):
        name = ast.unparse(e.func)
        if name in _SAME_ITEMS and len(e.args) <= 1 and not (name == 'dict' and e.keywords):
            self.each(f, e.args, path)
        elif isinstance(e.func, ast.Attribute) and e.func.attr == 'get':
            owner = f.live(e.func.value)
            if isinstance(owner, contextvars.ContextVar):
                self.context_variable(f, e, owner, path)
            else:
                self.constant(f, e, owner, (_ANY, *path))
            self.each(f, e.args[1:], path)
        else:
            func = f.live(e.func)
            if not inspect.isfunction(func):
                f.refuse(e, 'a call to something that is not a function of ours')
            self.function(func, path)

    def context_variable(self, f, e, var, path):
        """`VAR.get()`: its default, and whatever its own module puts in with `VAR.set(...)`."""
        setter = f'{ast.unparse(e.func.value)}.set'
        tree = ast.parse(inspect.getsource(f.module))
        homes = [_Function(getattr(f.module, n.name)) for n in tree.body if isinstance(n, ast.FunctionDef)
                 and any(isinstance(c, ast.Call) and ast.unparse(c.func) == setter for c in ast.walk(n))]
        puts = [(h, c) for h in homes for c in h.nodes if isinstance(c, ast.Call) and ast.unparse(c.func) == setter]
        if not puts or len(puts) != sum(ast.unparse(n) == setter for n in ast.walk(tree)
                                        if isinstance(n, ast.Attribute)):
            f.refuse(e, 'a context variable set in no plain function of its module')
        self.constant(f, e, var.get(None), path)
        for home, c in puts:
            self.expr(home, c.args[0], path)

    def local(self, f, name, path):
        """A local name: every value it is given, then everything added to it."""
        if not self.once('local', f.module.__name__, f.name, name, path):
            return
        for n in f.nodes:
            if not (isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store)):
                continue
            p = f.parent[n]
            if isinstance(p, (ast.AugAssign, ast.NamedExpr)) or isinstance(p, ast.Assign) and len(p.targets) == 1:
                self.expr(f, p.value, path)
            elif isinstance(p, ast.AnnAssign):
                self.each(f, [p.value] if p.value else [], path)
            elif isinstance(p, ast.withitem):
                self.expr(f, p.context_expr, path)
            elif isinstance(p, (ast.For, ast.comprehension)) and not path:
                self.expr(f, p.iter)
            else:
                f.refuse(n, 'a name given its value in a way it does not know')
        self.added(f, name, path)

    def added(self, f, name, path):
        """What is put into the list `name` after it is made, here or by a function it is passed to."""
        if not self.once('added', f.module.__name__, f.name, name, path):
            return
        for n in f.nodes:
            if not (isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load)):
                continue
            top, p = n, f.parent[n]
            while isinstance(p, ast.Subscript) and p.value is top:
                top, p = p, f.parent[p]
            if isinstance(top, ast.Subscript) and not isinstance(top.ctx, ast.Load):
                f.refuse(top, 'an item changed in place')
            if isinstance(p, ast.Attribute):
                call = f.parent[p]
                called = isinstance(call, ast.Call) and call.func is p
                if called and p.attr in _ADDS and top is n and not path:
                    self.each(f, call.args[1:] if p.attr == 'insert' else call.args)
                elif not (called and p.attr in _READ_ONLY_METHODS):
                    f.refuse(call, f'a use of `{name}` that may add to it')
            elif isinstance(p, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and top is n:
                f.refuse(p, f'a second name for `{name}`')
            elif isinstance(p, (ast.Call, ast.keyword)) and top is n:
                self.passed(f, n, p, path)

    def passed(self, f, n, p, path):
        """The list handed to another function: read what that function adds to it."""
        call = f.parent[p] if isinstance(p, ast.keyword) else p
        if ast.unparse(call.func) in _READ_ONLY_CALLS:
            return
        if isinstance(call.func, ast.Attribute) and call.func.attr in _ADDS \
                and isinstance(call.func.value, ast.Name) and call.func.value.id in f.given:
            return                                        # copied into another local list, which changes nothing here
        func = f.live(call.func)
        if not inspect.isfunction(func):
            f.refuse(call, f'`{n.id}` passed to something that is not a function of ours')
        helper = _Function(func)
        param = p.arg if isinstance(p, ast.keyword) else dict(enumerate(helper.params)).get(call.args.index(n))
        if param not in helper.all_params:
            f.refuse(call, f'`{n.id}` passed on in a way it does not know')
        self.added(helper, param, path)


def returned_codes(func):
    """`{code: {modules it comes from}}` for every code `func` can return; the part before ':' only."""
    walk = _Walk()
    walk.function(func)
    return walk.codes
