import { useState } from 'react';
import PageHeader from '../../components/common/PageHeader';
import SearchBar from '../../components/common/SearchBar';
import DataTable from '../../components/common/DataTable';
import FormModal from '../../components/common/FormModal';
import ConfirmDialog from '../../components/common/ConfirmDialog';
import { Input, Select, Textarea, Tabs } from '../../components/common/FormField';
import UnitNameSelect from '../../components/common/UnitNameSelect';
import useCrud from '../../hooks/useCrud';
import { productsAPI, categoriesAPI } from '../../api/endpoints';
import {
  UNIT_KIND_PRESETS,
  getUnitsSummary,
  suggestSecondaryFactor,
  suggestTertiaryFactor,
} from '../../utils/productUnits';

const CAT_COLUMNS = [
  { field: 'name', headerName: 'Nombre' },
  { field: 'description', headerName: 'Descripción' },
  { field: 'is_active', headerName: 'Activo', render: (r) => r.is_active ? 'Sí' : 'No' },
];

const PROD_COLUMNS = [
  { field: 'code', headerName: 'Código', width: 120 },
  { field: 'name', headerName: 'Nombre' },
  { field: 'category_name', headerName: 'Categoría', render: (r) => r.category_name || '—' },
  {
    field: 'unit_kind',
    headerName: 'Tipo',
    render: (r) => UNIT_KIND_PRESETS[r.unit_kind]?.label || r.unit_kind || '—',
  },
  {
    field: 'units_summary',
    headerName: 'Presentación',
    render: (r) => getUnitsSummary(r) || `1 ${r.unit_base_name || 'Unidad'}`,
  },
  { field: 'is_active', headerName: 'Activo', render: (r) => r.is_active ? 'Sí' : 'No' },
];

const EMPTY_CAT = { name: '', description: '' };
const EMPTY_PROD = {
  code: '',
  name: '',
  category: '',
  unit_kind: 'EGGS',
  unit_base_name: UNIT_KIND_PRESETS.EGGS.unit_base_name,
  unit_secondary_name: UNIT_KIND_PRESETS.EGGS.unit_secondary_name,
  unit_tertiary_name: UNIT_KIND_PRESETS.EGGS.unit_tertiary_name,
  enable_secondary_unit: true,
  enable_tertiary_unit: true,
  units_per_carton: UNIT_KIND_PRESETS.EGGS.units_per_carton,
  cartons_per_box: UNIT_KIND_PRESETS.EGGS.cartons_per_box,
  stock_minimo: '0',
  is_perishable: false,
  vida_util_dias: '',
  precio_venta_sugerido: '0',
};

export default function CatalogPage() {
  const [tab, setTab] = useState(0);
  const [search, setSearch] = useState('');
  const categories = useCrud(categoriesAPI);
  const products = useCrud(productsAPI);
  const [catModal, setCatModal] = useState(false);
  const [catEditing, setCatEditing] = useState(null);
  const [catForm, setCatForm] = useState(EMPTY_CAT);
  const [catDelete, setCatDelete] = useState(null);
  const [prodModal, setProdModal] = useState(false);
  const [prodEditing, setProdEditing] = useState(null);
  const [prodForm, setProdForm] = useState(EMPTY_PROD);
  const [prodDelete, setProdDelete] = useState(null);
  const [saving, setSaving] = useState(false);
  const [prodError, setProdError] = useState('');

  const openCatCreate = () => { setCatEditing(null); setCatForm(EMPTY_CAT); setCatModal(true); };
  const openCatEdit = (r) => { setCatEditing(r); setCatForm({ name: r.name, description: r.description || '' }); setCatModal(true); };
  const submitCat = async () => {
    setSaving(true);
    try {
      if (catEditing) await categories.handleUpdate(catEditing.id, catForm);
      else await categories.handleCreate(catForm);
      setCatModal(false);
    } catch {
      // surfaced by useCrud on next request; intentionally ignored here
    }
    setSaving(false);
  };

  const openProdCreate = () => {
    setProdEditing(null);
    setProdForm(EMPTY_PROD);
    setProdError('');
    setProdModal(true);
  };
  const openProdEdit = (r) => {
    setProdEditing(r);
    setProdForm({
      code: r.code,
      name: r.name,
      category: r.category || '',
      unit_kind: r.unit_kind || 'EGGS',
      unit_base_name: r.unit_base_name || 'Unidad',
      unit_secondary_name: r.unit_secondary_name || 'Cartón',
      unit_tertiary_name: r.unit_tertiary_name || 'Caja',
      enable_secondary_unit: r.enable_secondary_unit ?? true,
      enable_tertiary_unit: r.enable_tertiary_unit ?? true,
      units_per_carton: r.units_per_carton || 30,
      cartons_per_box: r.cartons_per_box || 24,
      stock_minimo: r.stock_minimo ?? '0',
      is_perishable: r.is_perishable ?? false,
      vida_util_dias: r.vida_util_dias ?? '',
      precio_venta_sugerido: r.precio_venta_sugerido ?? '0',
    });
    setProdError('');
    setProdModal(true);
  };

  const applyKindPreset = (kind) => {
    const preset = UNIT_KIND_PRESETS[kind] || UNIT_KIND_PRESETS.OTHER;
    setProdForm((f) => ({
      ...f,
      unit_kind: kind,
      unit_base_name: preset.unit_base_name,
      unit_secondary_name: preset.unit_secondary_name,
      unit_tertiary_name: preset.unit_tertiary_name,
      enable_secondary_unit: preset.enable_secondary_unit,
      enable_tertiary_unit: preset.enable_tertiary_unit,
      units_per_carton: preset.units_per_carton,
      cartons_per_box: preset.cartons_per_box,
    }));
  };

  const submitProd = async () => {
    setProdError('');
    if (!prodForm.name) {
      setProdError('El nombre del producto es obligatorio.');
      return;
    }
    if (!prodForm.unit_base_name) {
      setProdError('Indique el nombre de la unidad base.');
      return;
    }
    if (prodForm.enable_secondary_unit && (!prodForm.unit_secondary_name || prodForm.units_per_carton < 1)) {
      setProdError('Configure la presentación secundaria o desactívela.');
      return;
    }
    if (prodForm.enable_tertiary_unit && (!prodForm.unit_tertiary_name || prodForm.cartons_per_box < 1)) {
      setProdError('Configure la presentación terciaria o desactívela.');
      return;
    }
    if (prodForm.is_perishable && (!prodForm.vida_util_dias || Number(prodForm.vida_util_dias) < 1)) {
      setProdError('Producto perecedero requiere vida útil en días (> 0).');
      return;
    }
    setSaving(true);
    try {
      const payload = { ...prodForm };
      if (!payload.category) delete payload.category;
      if (!prodEditing && !payload.code) delete payload.code;
      payload.stock_minimo = Number(payload.stock_minimo) || 0;
      payload.precio_venta_sugerido = Number(payload.precio_venta_sugerido) || 0;
      payload.vida_util_dias = payload.vida_util_dias ? Number(payload.vida_util_dias) : null;
      if (prodEditing) await products.handleUpdate(prodEditing.id, payload);
      else await products.handleCreate(payload);
      setProdModal(false);
    } catch (err) {
      const data = err.response?.data;
      const msg = data?.error?.message || data?.detail || (data && typeof data === 'object' ? JSON.stringify(data) : 'Error al guardar producto');
      setProdError(typeof msg === 'string' ? msg : JSON.stringify(msg));
    }
    setSaving(false);
  };

  const filter = (rows) => rows.filter((r) =>
    JSON.stringify(r).toLowerCase().includes(search.toLowerCase()),
  );

  const baseLabel = prodForm.unit_base_name || 'Unidad';
  const secondaryLabel = prodForm.unit_secondary_name || 'Cartón';
  const tertiaryLabel = prodForm.unit_tertiary_name || 'Caja';

  return (
    <>
      <PageHeader
        title="Catálogo"
        onAdd={tab === 0 ? openCatCreate : openProdCreate}
        addLabel={tab === 0 ? 'Nueva Categoría' : 'Nuevo Producto'}
      >
        <SearchBar value={search} onChange={setSearch} />
      </PageHeader>

      <Tabs tabs={['Categorías', 'Productos']} active={tab} onChange={setTab} />

      {tab === 0 && (
        <>
          <DataTable columns={CAT_COLUMNS} rows={filter(categories.rows)} loading={categories.loading}
            onEdit={openCatEdit} onDelete={(r) => setCatDelete(r)} />
          <FormModal open={catModal} onClose={() => setCatModal(false)} onSubmit={submitCat}
            title={catEditing ? 'Editar Categoría' : 'Nueva Categoría'} loading={saving}>
            <div className="space-y-4">
              <Input label="Nombre" required value={catForm.name} onChange={(e) => setCatForm({ ...catForm, name: e.target.value })} />
              <Textarea label="Descripción" value={catForm.description} onChange={(e) => setCatForm({ ...catForm, description: e.target.value })} />
            </div>
          </FormModal>
          <ConfirmDialog open={!!catDelete} onClose={() => setCatDelete(null)}
            onConfirm={async () => { await categories.handleDelete(catDelete.id); setCatDelete(null); }}
            title="Eliminar Categoría" message={`¿Eliminar "${catDelete?.name}"?`} />
        </>
      )}

      {tab === 1 && (
        <>
          <DataTable columns={PROD_COLUMNS} rows={filter(products.rows)} loading={products.loading}
            onEdit={openProdEdit} onDelete={(r) => setProdDelete(r)} />
          <FormModal open={prodModal} onClose={() => setProdModal(false)} onSubmit={submitProd}
            title={prodEditing ? 'Editar Producto' : 'Nuevo Producto'} loading={saving} maxWidth="md">
            <div className="space-y-4">
              {prodError && (
                <div className="px-4 py-3 rounded-xl border bg-red-50 text-red-700 border-red-200 text-sm">
                  {prodError}
                </div>
              )}
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <Input
                    label="Código" value={prodForm.code}
                    onChange={(e) => setProdForm({ ...prodForm, code: e.target.value })}
                    placeholder={prodEditing ? '' : 'Se generará PRD-XXXXXX'}
                    disabled={!!prodEditing}
                  />
                  {!prodEditing && (
                    <p className="text-[11px] text-gray-400 mt-1">
                      Dejálo vacío para generación automática, o sobreescribí para casos especiales.
                    </p>
                  )}
                </div>
                <Input
                  label="Nombre" required value={prodForm.name}
                  onChange={(e) => setProdForm({ ...prodForm, name: e.target.value })}
                />
              </div>
              <Select label="Categoría" value={prodForm.category}
                onChange={(e) => setProdForm({ ...prodForm, category: e.target.value })}>
                <option value="">— Sin categoría —</option>
                {categories.rows.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>

              <div className="border-t border-gray-100 pt-4">
                <h4 className="text-sm font-semibold text-charcoal mb-3">Unidades y presentaciones</h4>
                <Select label="Tipo de producto" value={prodForm.unit_kind}
                  onChange={(e) => applyKindPreset(e.target.value)}>
                  {Object.entries(UNIT_KIND_PRESETS).map(([key, preset]) => (
                    <option key={key} value={key}>{preset.label}</option>
                  ))}
                </Select>
                <p className="text-xs text-gray-400 mt-1">
                  Cambiar el tipo rellena los nombres y factores con valores sugeridos. Puede editarlos
                  abajo.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <UnitNameSelect
                  label="Unidad base (obligatoria)" required
                  unitKind={prodForm.unit_kind}
                  value={prodForm.unit_base_name}
                  onChange={(v) => setProdForm({ ...prodForm, unit_base_name: v })}
                />
                <div>
                  <UnitNameSelect
                    label="Presentación secundaria"
                    unitKind={prodForm.unit_kind}
                    value={prodForm.unit_secondary_name}
                    onChange={(v) => {
                      const suggested = suggestSecondaryFactor(prodForm.unit_kind, v);
                      setProdForm({
                        ...prodForm,
                        unit_secondary_name: v,
                        ...(suggested ? { units_per_carton: suggested } : {}),
                      });
                    }}
                    disabled={!prodForm.enable_secondary_unit}
                  />
                  <label className="flex items-center gap-2 text-xs text-gray-600 mt-1">
                    <input
                      type="checkbox"
                      checked={prodForm.enable_secondary_unit}
                      onChange={(e) => setProdForm({ ...prodForm, enable_secondary_unit: e.target.checked })}
                    />
                    Habilitar secundaria
                  </label>
                </div>
                <div>
                  <UnitNameSelect
                    label="Presentación terciaria"
                    unitKind={prodForm.unit_kind}
                    value={prodForm.unit_tertiary_name}
                    onChange={(v) => {
                      const suggested = suggestTertiaryFactor(prodForm.unit_kind, v);
                      setProdForm({
                        ...prodForm,
                        unit_tertiary_name: v,
                        ...(suggested ? { cartons_per_box: suggested } : {}),
                      });
                    }}
                    disabled={!prodForm.enable_tertiary_unit}
                  />
                  <label className="flex items-center gap-2 text-xs text-gray-600 mt-1">
                    <input
                      type="checkbox"
                      checked={prodForm.enable_tertiary_unit}
                      onChange={(e) => setProdForm({ ...prodForm, enable_tertiary_unit: e.target.checked })}
                      disabled={!prodForm.enable_secondary_unit}
                    />
                    Habilitar terciaria
                  </label>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <Input
                  label={`${baseLabel} por ${secondaryLabel}`} type="number" min="1"
                  value={prodForm.units_per_carton}
                  disabled={!prodForm.enable_secondary_unit}
                  onChange={(e) => setProdForm({ ...prodForm, units_per_carton: parseInt(e.target.value, 10) || 0 })}
                />
                <Input
                  label={`${secondaryLabel} por ${tertiaryLabel}`} type="number" min="1"
                  value={prodForm.cartons_per_box}
                  disabled={!prodForm.enable_tertiary_unit}
                  onChange={(e) => setProdForm({ ...prodForm, cartons_per_box: parseInt(e.target.value, 10) || 0 })}
                />
              </div>

              <div className="px-3 py-2 rounded-lg bg-eggshell text-xs text-gray-500">
                {prodForm.enable_tertiary_unit ? (
                  <>
                    1 {tertiaryLabel} = {(prodForm.units_per_carton || 0) * (prodForm.cartons_per_box || 0)}{' '}
                    {baseLabel} ({prodForm.cartons_per_box} {secondaryLabel} × {prodForm.units_per_carton} {baseLabel})
                  </>
                ) : prodForm.enable_secondary_unit ? (
                  <>1 {secondaryLabel} = {prodForm.units_per_carton} {baseLabel}</>
                ) : (
                  <>Producto sin sub-presentaciones</>
                )}
              </div>

              <div className="border-t border-gray-100 pt-4">
                <h4 className="text-sm font-semibold text-charcoal mb-3">Inventario y precio</h4>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <Input
                    label={`Stock mínimo (${baseLabel})`} type="number" min="0" step="0.01"
                    value={prodForm.stock_minimo}
                    onChange={(e) => setProdForm({ ...prodForm, stock_minimo: e.target.value })}
                  />
                  <Input
                    label={`Precio sugerido (Q por ${baseLabel})`} type="number" min="0" step="0.01"
                    value={prodForm.precio_venta_sugerido}
                    onChange={(e) => setProdForm({ ...prodForm, precio_venta_sugerido: e.target.value })}
                  />
                  <div className="flex items-end">
                    <label className="flex items-center gap-2 text-sm text-gray-700">
                      <input
                        type="checkbox"
                        checked={prodForm.is_perishable}
                        onChange={(e) => setProdForm({ ...prodForm, is_perishable: e.target.checked })}
                      />
                      Producto perecedero
                    </label>
                  </div>
                </div>
                {prodForm.is_perishable && (
                  <div className="mt-3">
                    <Input
                      label="Vida útil (días)" required type="number" min="1"
                      value={prodForm.vida_util_dias}
                      onChange={(e) => setProdForm({ ...prodForm, vida_util_dias: e.target.value })}
                      placeholder="Ej. 30"
                    />
                    <p className="text-xs text-gray-400 mt-1">
                      Las compras de este producto exigirán fecha de vencimiento. Si está configurada,
                      el vencimiento se pre-rellena con fecha de compra + {prodForm.vida_util_dias || 'N'} días.
                    </p>
                  </div>
                )}
              </div>
            </div>
          </FormModal>
          <ConfirmDialog open={!!prodDelete} onClose={() => setProdDelete(null)}
            onConfirm={async () => { await products.handleDelete(prodDelete.id); setProdDelete(null); }}
            title="Eliminar Producto" message={`¿Eliminar "${prodDelete?.name}"?`} />
        </>
      )}
    </>
  );
}
