/**
 * Helpers para consumir las unidades flexibles del backend (Product).
 *
 * Cada Product tiene 3 niveles abstractos (UNIDAD/CARTON/CAJA) con labels y
 * factores configurables: `unit_base_name`, `unit_secondary_name`,
 * `unit_tertiary_name`, `units_per_carton`, `cartons_per_box`. Los flags
 * `enable_secondary_unit` y `enable_tertiary_unit` controlan si esas
 * presentaciones se exponen al usuario.
 */

export const UNIT_KIND_PRESETS = {
  EGGS: {
    label: 'Huevos',
    unit_base_name: 'Unidad',
    unit_secondary_name: 'Cartón',
    unit_tertiary_name: 'Caja',
    units_per_carton: 30,
    cartons_per_box: 24,
    enable_secondary_unit: true,
    enable_tertiary_unit: true,
  },
  WEIGHT: {
    label: 'Peso',
    unit_base_name: 'Kg',
    unit_secondary_name: 'Bolsa',
    unit_tertiary_name: 'Saco',
    units_per_carton: 25,
    cartons_per_box: 2,
    enable_secondary_unit: true,
    enable_tertiary_unit: true,
  },
  VOLUME: {
    label: 'Volumen',
    unit_base_name: 'Litro',
    unit_secondary_name: 'Galón',
    unit_tertiary_name: 'Tambo',
    units_per_carton: 4,
    cartons_per_box: 12,
    enable_secondary_unit: true,
    enable_tertiary_unit: true,
  },
  PIECE: {
    label: 'Pieza',
    unit_base_name: 'Pieza',
    unit_secondary_name: '',
    unit_tertiary_name: '',
    units_per_carton: 1,
    cartons_per_box: 1,
    enable_secondary_unit: false,
    enable_tertiary_unit: false,
  },
  OTHER: {
    label: 'Otro',
    unit_base_name: 'Unidad',
    unit_secondary_name: 'Pack',
    unit_tertiary_name: 'Bulto',
    units_per_carton: 1,
    cartons_per_box: 1,
    enable_secondary_unit: false,
    enable_tertiary_unit: false,
  },
};

export const UNIT_CODES = ['UNIDAD', 'CARTON', 'CAJA'];

/**
 * Catálogo curado de nombres de presentación por tipo de producto. Se usa
 * para poblar dropdowns en el formulario de productos para que el usuario no
 * tipee nombres libres (evita typos como "carton" vs "Cartón" vs "Cartones").
 *
 * El valor "__OTRO__" es un sentinel para mostrar un input de texto libre
 * cuando el usuario realmente necesita un nombre que no está en la lista.
 */
export const UNIT_NAME_OPTIONS = {
  EGGS: ['Unidad', 'Media docena', 'Docena', 'Cartón', 'Bandeja', 'Maple', 'Caja'],
  WEIGHT: ['Gramo', 'Kilogramo', 'Libra', 'Bolsa', 'Saco', 'Quintal', 'Tonelada'],
  VOLUME: ['Mililitro', 'Litro', 'Galón', 'Tambo', 'Barril', 'Botella'],
  PIECE: ['Pieza', 'Unidad', 'Pack', 'Docena', 'Caja'],
  OTHER: ['Unidad', 'Pack', 'Bolsa', 'Caja', 'Saco', 'Bulto', 'Lote'],
};

export const OTHER_NAME_SENTINEL = '__OTRO__';

/**
 * Factores sugeridos cuando el usuario elige un nombre de presentación. La
 * clave externa es el unit_kind; la clave interna, el nombre de la unidad.
 *
 * - `secondary[name]`: cuántas unidades base caben en 1 unidad secundaria
 *   (ej. EGGS · Cartón → 30 unidades, WEIGHT · Saco → 50 kilogramos)
 * - `tertiary[name]`: cuántas unidades secundarias caben en 1 unidad terciaria
 *   (ej. EGGS · Caja → 12 cartones)
 *
 * Si el nombre no figura, el factor queda sin cambios y el usuario lo edita
 * manualmente.
 */
export const UNIT_FACTOR_SUGGESTIONS = {
  EGGS: {
    secondary: {
      'Media docena': 6,
      'Docena': 12,
      'Cartón': 30,
      'Bandeja': 30,
      'Maple': 30,
      'Caja': 360,
    },
    tertiary: {
      'Caja': 12,
      'Bandeja': 1,
      'Maple': 1,
    },
  },
  WEIGHT: {
    secondary: {
      'Kilogramo': 1000,
      'Libra': 454,
      'Bolsa': 25,
      'Saco': 50,
      'Quintal': 100,
      'Tonelada': 1000,
    },
    tertiary: {
      'Saco': 2,
      'Quintal': 4,
      'Tonelada': 20,
    },
  },
  VOLUME: {
    secondary: {
      'Litro': 1000,
      'Galón': 3785,
      'Tambo': 200,
      'Barril': 159,
      'Botella': 750,
    },
    tertiary: {
      'Tambo': 4,
      'Barril': 3,
    },
  },
  PIECE: {
    secondary: {
      'Pack': 6,
      'Docena': 12,
      'Caja': 24,
    },
    tertiary: {
      'Caja': 4,
    },
  },
  OTHER: { secondary: {}, tertiary: {} },
};

export function suggestSecondaryFactor(unitKind, name) {
  return UNIT_FACTOR_SUGGESTIONS[unitKind]?.secondary?.[name] ?? null;
}

export function suggestTertiaryFactor(unitKind, name) {
  return UNIT_FACTOR_SUGGESTIONS[unitKind]?.tertiary?.[name] ?? null;
}

/**
 * Devuelve la lista de opciones de nombre para un unit_kind dado, garantizando
 * que el nombre actual esté incluido (aunque venga de un producto viejo con
 * un nombre fuera del catálogo curado).
 */
export function getUnitNameOptions(unitKind, currentValue) {
  const base = UNIT_NAME_OPTIONS[unitKind] || UNIT_NAME_OPTIONS.OTHER;
  if (!currentValue) return base;
  if (base.includes(currentValue)) return base;
  return [currentValue, ...base];
}

/**
 * Returns the product-specific label for a unit code, or the raw code if no
 * product is provided.
 */
export function getUnitLabel(product, unitCode) {
  if (!product || !unitCode) return unitCode || '';
  if (unitCode === 'UNIDAD') return product.unit_base_name || 'Unidad';
  if (unitCode === 'CARTON') return product.unit_secondary_name || 'Cartón';
  if (unitCode === 'CAJA') return product.unit_tertiary_name || 'Caja';
  return unitCode;
}

/**
 * Returns an ordered list of `{code, label, factor}` for the enabled
 * presentations of the given product. Always includes UNIDAD; secondary and
 * tertiary depend on the `enable_*_unit` flags. `factor` is the number of
 * base units per one of that presentation.
 */
export function getEnabledUnits(product) {
  if (!product) return [];
  const units = [{
    code: 'UNIDAD',
    label: product.unit_base_name || 'Unidad',
    factor: 1,
  }];
  if (product.enable_secondary_unit) {
    units.push({
      code: 'CARTON',
      label: product.unit_secondary_name || 'Cartón',
      factor: Number(product.units_per_carton) || 1,
    });
  }
  if (product.enable_tertiary_unit) {
    units.push({
      code: 'CAJA',
      label: product.unit_tertiary_name || 'Caja',
      factor:
        (Number(product.units_per_carton) || 1) *
        (Number(product.cartons_per_box) || 1),
    });
  }
  return units;
}

/**
 * Default unit code for a freshly-selected product. Always UNIDAD because it
 * is guaranteed to be enabled.
 */
export const DEFAULT_UNIT = 'UNIDAD';

/**
 * Returns a short summary of the product's unit configuration suitable for
 * tooltips or autocomplete items, e.g.
 *   "30 Unidad/Cartón · 24 Cartón/Caja"
 */
export function getUnitsSummary(product) {
  if (!product) return '';
  const parts = [];
  if (product.enable_secondary_unit) {
    parts.push(
      `${product.units_per_carton} ${product.unit_base_name || 'Unidad'}/${product.unit_secondary_name || 'Cartón'}`,
    );
  }
  if (product.enable_tertiary_unit) {
    parts.push(
      `${product.cartons_per_box} ${product.unit_secondary_name || 'Cartón'}/${product.unit_tertiary_name || 'Caja'}`,
    );
  }
  return parts.join(' · ');
}
