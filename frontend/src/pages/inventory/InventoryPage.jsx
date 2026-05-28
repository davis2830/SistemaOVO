import { useMemo, useState } from 'react';
import PageHeader from '../../components/common/PageHeader';
import SearchBar from '../../components/common/SearchBar';
import DataTable from '../../components/common/DataTable';
import FormModal from '../../components/common/FormModal';
import StatusBadge from '../../components/common/StatusBadge';
import { Input, Tabs } from '../../components/common/FormField';
import useCrud from '../../hooks/useCrud';
import { warehousesAPI, batchesAPI, movementsAPI, productsAPI } from '../../api/endpoints';
import { getUnitLabel, getEnabledUnits } from '../../utils/productUnits';

const formatStock = (qty, product) => {
  const value = Number(qty || 0);
  const baseLabel = getUnitLabel(product, 'UNIDAD') || 'Unidad';
  if (!product) return `${value} ${baseLabel}`;
  const units = getEnabledUnits(product);
  const top = units[units.length - 1];
  if (!top || top.factor === 1) return `${value} ${baseLabel}`;
  const converted = value / top.factor;
  return `${value} ${baseLabel} (≈ ${converted.toFixed(2)} ${top.label})`;
};

const WH_COLUMNS = [
  { field: 'name', headerName: 'Nombre' },
  { field: 'address', headerName: 'Dirección' },
  { field: 'is_active', headerName: 'Activo', render: (r) => r.is_active ? 'Sí' : 'No' },
];

const buildBatchColumns = (productById) => [
  { field: 'batch_number', headerName: 'Lote' },
  {
    field: 'product_name',
    headerName: 'Producto',
    render: (r) => (r.product_code ? `${r.product_code} — ` : '') + (r.product_name || '—'),
  },
  { field: 'warehouse_name', headerName: 'Bodega', render: (r) => r.warehouse_name || '—' },
  {
    field: 'qty_remaining',
    headerName: 'Stock restante',
    render: (r) => {
      const product = productById[r.product];
      const value = Number(r.qty_remaining || 0);
      const minimo = product ? Number(product.stock_minimo || 0) : 0;
      const isLow = minimo > 0 && value <= minimo;
      return (
        <span className={isLow ? 'text-red-600 font-medium' : ''}>
          {formatStock(r.qty_remaining, product)}
          {isLow && <span className="ml-1 text-[11px] text-red-500">(bajo mínimo {minimo})</span>}
        </span>
      );
    },
  },
  { field: 'status', headerName: 'Estado', render: (r) => <StatusBadge status={r.status} /> },
  { field: 'entry_date', headerName: 'Fecha Entrada' },
];

const buildMovColumns = (productById) => [
  { field: 'movement_type', headerName: 'Tipo', render: (r) => <StatusBadge status={r.movement_type} /> },
  {
    field: 'quantity',
    headerName: 'Cantidad',
    render: (r) => {
      const product = productById[r.product];
      const baseLabel = getUnitLabel(product, 'UNIDAD') || 'Unidad';
      return `${Number(r.quantity || 0)} ${baseLabel}`;
    },
  },
  { field: 'batch_number', headerName: 'Lote', render: (r) => r.batch_number || '—' },
  { field: 'reference_type', headerName: 'Referencia' },
  { field: 'created_at', headerName: 'Fecha', render: (r) => new Date(r.created_at).toLocaleString() },
];

const EMPTY_WH = { name: '', address: '' };

export default function InventoryPage() {
  const [tab, setTab] = useState(0);
  const [search, setSearch] = useState('');
  const warehouses = useCrud(warehousesAPI);
  const batches = useCrud(batchesAPI);
  const movements = useCrud(movementsAPI, { autoLoad: false });
  const products = useCrud(productsAPI);

  const productById = useMemo(
    () => Object.fromEntries(products.rows.map((p) => [p.id, p])),
    [products.rows],
  );
  const batchColumns = useMemo(() => buildBatchColumns(productById), [productById]);
  const movColumns = useMemo(() => buildMovColumns(productById), [productById]);

  const [whModal, setWhModal] = useState(false);
  const [whEditing, setWhEditing] = useState(null);
  const [whForm, setWhForm] = useState(EMPTY_WH);
  const [saving, setSaving] = useState(false);

  const openWhCreate = () => { setWhEditing(null); setWhForm(EMPTY_WH); setWhModal(true); };
  const openWhEdit = (r) => { setWhEditing(r); setWhForm({ name: r.name, address: r.address || '' }); setWhModal(true); };

  const handleWhSubmit = async () => {
    setSaving(true);
    try {
      if (whEditing) await warehouses.handleUpdate(whEditing.id, whForm);
      else await warehouses.handleCreate(whForm);
      setWhModal(false);
    } catch {}
    setSaving(false);
  };

  const handleTabChange = (i) => {
    setTab(i);
    if (i === 2) movements.refresh();
  };

  const filter = (rows) => rows.filter((r) =>
    JSON.stringify(r).toLowerCase().includes(search.toLowerCase())
  );

  return (
    <>
      <PageHeader title="Inventario" onAdd={tab === 0 ? openWhCreate : undefined} addLabel="Nueva Bodega">
        <SearchBar value={search} onChange={setSearch} />
      </PageHeader>

      <Tabs tabs={['Bodegas', 'Lotes', 'Movimientos']} active={tab} onChange={handleTabChange} />

      {tab === 0 && (
        <>
          <DataTable columns={WH_COLUMNS} rows={filter(warehouses.rows)} loading={warehouses.loading}
            onEdit={openWhEdit} />
          <FormModal open={whModal} onClose={() => setWhModal(false)} onSubmit={handleWhSubmit}
            title={whEditing ? 'Editar Bodega' : 'Nueva Bodega'} loading={saving}>
            <div className="space-y-4">
              <Input label="Nombre" required value={whForm.name} onChange={(e) => setWhForm({ ...whForm, name: e.target.value })} />
              <Input label="Dirección" value={whForm.address} onChange={(e) => setWhForm({ ...whForm, address: e.target.value })} />
            </div>
          </FormModal>
        </>
      )}
      {tab === 1 && <DataTable columns={batchColumns} rows={filter(batches.rows)} loading={batches.loading} />}
      {tab === 2 && <DataTable columns={movColumns} rows={filter(movements.rows)} loading={movements.loading} />}
    </>
  );
}
