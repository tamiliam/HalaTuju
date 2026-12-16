"""Which codes can a function RETURN, and which module does each one come from (TD-660).

`returned_codes(consent_blockers)` starts at the function's return values and follows only what feeds them:
a local name to every value it is given and everything appended to it, a call to what that function returns, a
constant to its live value. It does not follow a call whose result only decides a branch, so the verdict engine
stays out. Both sides of a branch count.

In those functions a line it cannot read RAISES `GateWalkError`; it is never skipped, because it could hide a
code. A list of codes may only be used in the ways `use` names; a second name for it, or a place in another
object, is an error. When that happens, write the product line plainly or teach this file the new shape; do not
make it skip.

Not seen, because it is not in a function that feeds the answer:
- a list or a constant changed by any other function;
- a code added AROUND the gate by a caller. `views/consent.py` calls `consent_blockers(app)` and adds
  `checks_unavailable` when it fails; a new code put in there is outside this walk.
"""
import ast
import contextvars
import importlib
import inspect
import logging
import re
import sys

#: Calls that hand back the items of their first argument.
_SAME_ITEMS = ('list', 'tuple', 'set', 'frozenset', 'sorted', 'reversed', 'dict', 'dict.fromkeys')
#: Calls that only look at what they are given.
_LOOKS = ('len', 'any', 'all', 'bool', 'str', 'isinstance')
_ADDS = ('append', 'add', 'extend', 'update', 'insert')
_COPIES_IN = ('extend', 'update')
#: Methods of a list or a set that put nothing in.
_READ_ONLY_METHODS = ('index', 'count', 'copy', 'remove', 'discard', 'pop', 'clear', 'sort', 'reverse')
_DISPLAYS = (ast.List, ast.Tuple, ast.Set, ast.Dict)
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
        self.refuse(expr, 'a name it cannot find: it is passed to a call the walk cannot follow, '
                         'or it is not a name of this module')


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
                self.constant(f, node, v if v is None or isinstance(v, str) else f.refuse(node, 'a list in a list'))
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
            self.items(f, e.elts)
        elif isinstance(e, (ast.List, ast.Tuple)) and isinstance(path[0], int) and not any(
                isinstance(x, ast.Starred) for x in e.elts):
            self.expr(f, e.elts[path[0]], path[1:])
        elif isinstance(e, ast.Dict) and path and all(isinstance(k, ast.Constant) for k in e.keys):
            picked = [v for k, v in zip(e.keys, e.values) if path[0] in (_ANY, k.value)]
            self.each(f, picked or f.refuse(e, f'no {path[0]!r} in it'), path[1:])
        elif isinstance(e, (ast.ListComp, ast.SetComp, ast.GeneratorExp)) and not path:
            self.items(f, [e.elt])
        elif isinstance(e, ast.JoinedStr) and not path and isinstance(e.values[0], ast.Constant) \
                and ':' in e.values[0].value:
            self.constant(f, e, e.values[0].value)
        elif isinstance(e, ast.Subscript) and self.table(f, e) is not None:
            self.constant(f, e, self.table(f, e), (_ANY, *path))
        elif isinstance(e, ast.Subscript) and isinstance(e.slice, ast.Constant):
            self.expr(f, e.value, (e.slice.value, *path))
        elif isinstance(e, ast.Name) and e.id in f.all_params:
            f.refuse(e, 'a code that comes in as an argument')
        elif isinstance(e, ast.Name) and e.id in f.given:
            self.local(f, e.id, path)
        elif isinstance(e, (ast.Name, ast.Attribute)):
            self.unchanged(f, e)
            self.constant(f, e, f.live(e), path)
        elif isinstance(e, ast.Call):
            self.call(f, e, path)
        else:
            f.refuse(e, 'a shape it does not know')

    def each(self, f, exprs, path=()):
        for x in exprs:
            self.expr(f, x, path)

    def items(self, f, exprs):
        """What is put in a list one by one: each must be ONE code, so no list of codes hides inside another."""
        for x in exprs:
            if not isinstance(x, ast.Starred) and not self.one_code(f, x):
                f.refuse(x, 'put in a list, and the walk cannot say that it is one code')
            self.expr(f, x)

    def call(self, f, e, path):
        name = ast.unparse(e.func)
        if name in _SAME_ITEMS and len(e.args) <= 1 and not (name == 'dict' and e.keywords):
            self.each(f, e.args, path)
        elif isinstance(e.func, ast.Attribute) and e.func.attr == 'get':
            owner = f.live(e.func.value)
            if isinstance(owner, contextvars.ContextVar):
                self.context_variable(f, e, owner, path)
            else:
                self.unchanged(f, e.func.value)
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

    def table(self, f, e):
        """The live constant dictionary that `_D[key]` or `_D.get(key)` reads, or None."""
        owner = e.value if isinstance(e, ast.Subscript) else getattr(e.func, 'value', None)
        if not isinstance(owner, ast.Name) or owner.id in f.all_params | f.given | f.inner \
                or isinstance(e, ast.Call) and e.func.attr != 'get':
            return None
        if not isinstance(f.live(owner), dict):
            return None
        self.unchanged(f, owner)
        return f.live(owner)

    def unchanged(self, f, e):
        """A constant that can be changed must not be, in the function that reads it. Other mentions of it there
        are refused, but for looking a code up in a dictionary of single codes."""
        value = f.live(e)
        if value is None or isinstance(value, (str, tuple, frozenset)):
            return
        single = isinstance(value, dict) and all(v is None or isinstance(v, str) for v in value.values())
        for n in f.nodes:
            if n is not e and isinstance(n, (ast.Name, ast.Attribute)) and ast.unparse(n) == ast.unparse(e):
                p = f.parent[n]
                if not (single and (isinstance(p, ast.Subscript) and isinstance(p.ctx, ast.Load)
                                    or isinstance(p, ast.Attribute) and p.attr == 'get')):
                    f.refuse(p, f'the constant `{ast.unparse(e)}` is used here in a way the walk cannot rule out a change '
                             '(for a copy, use `dict(...)` or `list(...)` once, in one place)')

    def local(self, f, name, path):
        """A local name: every value it is given, then everything added to it."""
        if not self.once('local', f.module.__name__, f.name, name, path):
            return
        for n in f.nodes:
            if isinstance(n, (ast.Global, ast.Nonlocal)) and name in n.names:
                f.refuse(n, f'`{name}` is shared with another function')
            if not (isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store)):
                continue
            p = f.parent[n]
            if isinstance(p, ast.AugAssign) or isinstance(p, ast.Assign) and len(p.targets) == 1:
                self.expr(f, p.value, path)
            elif isinstance(p, ast.NamedExpr):
                self.expr(f, p.value, path)
                if path or not self.one_code(f, n):
                    self.use(f, p, name, path)             # `(codes := ...)` hands the list on as well
            elif isinstance(p, ast.AnnAssign):
                self.each(f, [p.value] if p.value else [], path)
            elif isinstance(p, ast.withitem):
                self.expr(f, p.context_expr, path)
            elif isinstance(p, (ast.For, ast.comprehension)) and not path:
                self.expr(f, p.iter)
            elif isinstance(p, (ast.For, ast.comprehension)):
                f.refuse(n, f'`{name}` is also a loop or comprehension variable here; rename the loop variable '
                            'and the walk can read it')
            else:
                f.refuse(n, 'a name given its value in a way it does not know')
        self.added(f, name, path)

    def one_code(self, f, e, seen=()):
        """Is this ONE code or None, so that nothing can be added to it? False when the walk cannot say."""
        if isinstance(e, ast.Constant):
            return e.value is None or isinstance(e.value, str)
        if isinstance(e, ast.JoinedStr):
            return True
        if isinstance(e, (ast.IfExp, ast.BoolOp)):
            return all(self.one_code(f, x, seen) for x in (e.values if isinstance(e, ast.BoolOp) else (e.body, e.orelse)))
        if isinstance(e, ast.Name) and e.id in f.given - f.all_params:
            if (f.name, e.id) in seen:
                return True
            ways = [f.parent[n] for n in f.nodes
                    if isinstance(n, ast.Name) and n.id == e.id and isinstance(n.ctx, ast.Store)]
            # An item of a list of codes is one code: `items` refuses a list inside a list.
            return all(isinstance(p, (ast.For, ast.comprehension))
                       or isinstance(p, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and p.value is not None
                       and self.one_code(f, p.value, (*seen, (f.name, e.id))) for p in ways)
        if isinstance(e, ast.Name) and e.id not in f.all_params | f.inner:
            return f.live(e) is None or isinstance(f.live(e), str)
        if isinstance(e, (ast.Subscript, ast.Call)) and self.table(f, e) is not None:
            return all(v is None or isinstance(v, str) for v in self.table(f, e).values()) and (
                isinstance(e, ast.Subscript) or all(self.one_code(f, x, seen) for x in e.args[1:]))
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id not in _SAME_ITEMS + _LOOKS:
            func = f.live(e.func)
            if inspect.isfunction(func) and (func.__module__, func.__name__) not in seen:
                g = _Function(func)
                return all(self.one_code(g, x, (*seen, (func.__module__, func.__name__))) for x in g.answers())
        return False

    def added(self, f, name, path):
        """What is put into the list `name` after it is made, here or by a function it is passed to."""
        if not self.once('added', f.module.__name__, f.name, name, path):
            return
        uses = [n for n in f.nodes if isinstance(n, ast.Name) and n.id == name]
        if not path and name not in f.all_params and self.one_code(f, uses[0]):
            return
        for n in uses:
            if isinstance(n.ctx, ast.Load):
                self.use(f, n, name, path)
            elif name in f.all_params and isinstance(f.parent[n], ast.AugAssign):
                self.expr(f, f.parent[n].value, path)      # `codes += [...]` changes the caller's list

    def use(self, f, top, name, path):
        """One use of the list of codes `name` (or of the object that holds it, at `path`). Uses that cannot add to
        it pass, what is added is read, and EVERYTHING ELSE is refused: there is no silent way out of here."""
        start, p = top, f.parent[top]
        while isinstance(p, ast.Subscript) and p.value is top:
            if not isinstance(p.ctx, ast.Load):
                f.refuse(p, 'an item changed in place')
            if not path:
                return                                     # one code, or a slice, which is a copy
            if not isinstance(p.slice, ast.Constant):
                f.refuse(p, f'an item of `{name}` it cannot tell')
            if p.slice.value != path[0]:
                return                                     # another item, not the codes
            top, path, p = p, path[1:], f.parent[p]
        inside = False                                     # put in a new list, tuple, set or dictionary?
        while True:
            items_only = not path and not inside           # only its codes are read or copied, not the list itself
            if isinstance(p, (ast.Compare, ast.Expr, ast.FormattedValue, ast.If, ast.While, ast.Assert)) \
                    or isinstance(p, ast.UnaryOp) and isinstance(p.op, ast.Not) \
                    or isinstance(p, ast.IfExp) and p.test is top \
                    or isinstance(p, ast.comprehension) and p.iter is not top:
                return
            if items_only and (isinstance(p, (ast.BinOp, ast.Starred, ast.YieldFrom, ast.For, ast.comprehension))
                               or isinstance(p, ast.AugAssign) and p.value is top):
                return
            if isinstance(p, (ast.Return, ast.Yield)):
                if name in f.all_params or not any(p.value is x for x in f.answers()):
                    f.refuse(p, f'`{name}` handed back under another name')
                return                                     # the caller follows it from there
            if isinstance(p, _DISPLAYS):
                inside = True
            elif not isinstance(p, (ast.IfExp, ast.BoolOp)):
                break
            top, p = p, f.parent[p]
        if isinstance(p, ast.Attribute) and top is start:
            call = f.parent[p]
            if isinstance(call, ast.Call) and call.func is p and items_only:
                if p.attr in _ADDS:
                    put_in = self.each if p.attr in _COPIES_IN else self.items
                    return put_in(f, call.args[1:] if p.attr == 'insert' else call.args)
                if p.attr in _READ_ONLY_METHODS:
                    return None
        elif isinstance(p, (ast.Call, ast.keyword)):
            return self.passed(f, top, p, name, path, inside)
        f.refuse(p if hasattr(p, 'lineno') else top, f'a use of `{name}` that may add to it, or a second name for it')

    def passed(self, f, top, p, name, path, inside):
        """The list handed to a call: a look, a copy, or a function of ours whose additions are read."""
        call = f.parent[p] if isinstance(p, ast.keyword) else p
        func_name, method = ast.unparse(call.func), getattr(call.func, 'attr', None)
        owner = getattr(call.func, 'value', None)
        on_local = isinstance(owner, ast.Name) and owner.id in f.given
        if func_name in _LOOKS or not path and not inside and (
                func_name in _SAME_ITEMS or on_local and method in _COPIES_IN):
            return
        if method and not on_local and isinstance(owner, ast.Name) and owner.id not in f.all_params \
                and isinstance(f.live(owner), logging.Logger):
            return
        func = f.live(call.func)
        if inside or not inspect.isfunction(func):
            f.refuse(call, f'`{name}` passed to something it cannot follow')
        helper = _Function(func)
        param = p.arg if isinstance(p, ast.keyword) else dict(enumerate(helper.params)).get(call.args.index(top))
        if param not in helper.all_params or any(isinstance(x, ast.Starred) for x in call.args):
            f.refuse(call, f'`{name}` passed on in a way it does not know')
        self.added(helper, param, path)


def returned_codes(func):
    """`{code: {modules it comes from}}` for every code `func` can return; the part before ':' only."""
    walk = _Walk()
    walk.function(func)
    return walk.codes
