'use client'

import { useState } from 'react'
import { formatIc, validateIc, IC_ERROR_KEYS } from '@/lib/ic-utils'
import { useT } from '@/lib/i18n'

interface IcInputProps {
  value: string
  onChange: (digits: string) => void
  onValidChange?: (isValid: boolean) => void
  error?: string | null
  label?: string
  placeholder?: string
  disabled?: boolean
}

export default function IcInput({
  value,
  onChange,
  onValidChange,
  error: externalError,
  label,
  placeholder = 'XXXXXX-XX-XXXX',
  disabled = false,
}: IcInputProps) {
  const { t } = useT()
  const [touched, setTouched] = useState(false)

  const formatted = formatIc(value)
  const code = touched && value.length > 0 ? validateIc(value) : null
  const validationError = code ? t(IC_ERROR_KEYS[code]) : null
  const displayError = externalError || validationError

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    // Extract only digits from the input
    const raw = e.target.value.replace(/\D/g, '').slice(0, 12)
    onChange(raw)

    if (onValidChange) {
      onValidChange(raw.length === 12 && validateIc(raw) === null)
    }
  }

  return (
    <div>
      {label && (
        <label className="block text-sm font-medium text-ground-700 mb-1">
          {label} <span className="text-critical-600">*</span>
        </label>
      )}
      <input
        type="text"
        inputMode="numeric"
        value={formatted}
        onChange={handleChange}
        onBlur={() => setTouched(true)}
        placeholder={placeholder}
        disabled={disabled}
        className={`w-full px-3 py-2.5 border rounded-lg text-sm tracking-wider focus:ring-1 outline-none ${
          displayError
            ? 'border-critical-300 focus:border-critical-500 focus:ring-critical-500'
            : 'border-ground-300 focus:border-brand-shape focus:ring-brand-shape'
        }`}
      />
      {displayError && (
        <p className="mt-1 text-xs text-critical-600">{displayError}</p>
      )}
    </div>
  )
}
