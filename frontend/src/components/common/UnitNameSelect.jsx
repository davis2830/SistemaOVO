import { useState, useEffect } from 'react';
import { Select, Input } from './FormField';
import { getUnitNameOptions, OTHER_NAME_SENTINEL } from '../../utils/productUnits';

/**
 * Dropdown de nombres de presentación (Unidad / Cartón / Caja / ...) con
 * fallback a texto libre eligiendo "Otro...".
 *
 * Mantiene el valor como string; el padre solo necesita pasar value/onChange.
 * Si el valor inicial no está en el catálogo (productos viejos), lo agrega
 * automáticamente al principio de la lista para no perderlo.
 */
export default function UnitNameSelect({
  label,
  required,
  unitKind,
  value,
  onChange,
  disabled,
}) {
  const options = getUnitNameOptions(unitKind, value);
  const inCatalog = !value || options.includes(value);
  const [customMode, setCustomMode] = useState(!inCatalog);

  useEffect(() => {
    if (!value) {
      setCustomMode(false);
      return;
    }
    if (!options.includes(value)) setCustomMode(true);
  }, [value, unitKind]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSelect = (e) => {
    const next = e.target.value;
    if (next === OTHER_NAME_SENTINEL) {
      setCustomMode(true);
      onChange('');
    } else {
      setCustomMode(false);
      onChange(next);
    }
  };

  if (customMode) {
    return (
      <div>
        <Input
          label={label}
          required={required}
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Ingrese nombre"
        />
        <button
          type="button"
          className="text-[11px] text-yolk hover:text-accent mt-1"
          onClick={() => {
            setCustomMode(false);
            onChange(options[0] || '');
          }}
          disabled={disabled}
        >
          ← Volver al catálogo
        </button>
      </div>
    );
  }

  return (
    <Select
      label={label}
      required={required}
      value={value || ''}
      disabled={disabled}
      onChange={handleSelect}
    >
      <option value="" disabled>— Seleccionar —</option>
      {options.map((opt) => (
        <option key={opt} value={opt}>{opt}</option>
      ))}
      <option value={OTHER_NAME_SENTINEL}>Otro…</option>
    </Select>
  );
}
