import { useState } from 'react';
import PageHeader from '../../components/common/PageHeader';
import SearchBar from '../../components/common/SearchBar';
import DataTable from '../../components/common/DataTable';
import FormModal from '../../components/common/FormModal';
import ConfirmDialog from '../../components/common/ConfirmDialog';
import { Input, Select, Textarea, Tabs } from '../../components/common/FormField';
import useCrud from '../../hooks/useCrud';
import { productsAPI, categoriesAPI } from '../../api/endpoints';
import { UNIT_KIND_PRESETS, getUnitsSummary } from '../../utils/productUnits';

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
    if (!prodForm.code || !prodForm.name) {
      setProdError('Código y nombre son obligatorios.');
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
    setSaving(true);
    try {
      const payload = { ...prodForm };
      if (!payload.category) delete payload.category;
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
                <Input
                  label="Código" required value={prodForm.code}
                  onChange={(e) => setProdForm({ ...prodForm, code: e.target.value })}
                />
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
                <Input
                  label="Unidad base (obligatoria)" required value={prodForm.unit_base_name}
                  onChange={(e) => setProdForm({ ...prodForm, unit_base_name: e.target.value })}
                  placeholder="Unidad / Kg / Litro"
                />
                <div>
                  <Input
                    label={`Presentación secundaria`} value={prodForm.unit_secondary_name}
                    onChange={(e) => setProdForm({ ...prodForm, unit_secondary_name: e.target.value })}
                    placeholder="Cartón / Bolsa / Galón"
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
                  <Input
                    label="Presentación terciaria" value={prodForm.unit_tertiary_name}
                    onChange={(e) => setProdForm({ ...prodForm, unit_tertiary_name: e.target.value })}
                    placeholder="Caja / Saco / Tambo"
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
