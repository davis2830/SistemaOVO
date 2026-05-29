import { useState } from 'react';
import PageHeader from '../../components/common/PageHeader';
import SearchBar from '../../components/common/SearchBar';
import DataTable from '../../components/common/DataTable';
import FormModal from '../../components/common/FormModal';
import ConfirmDialog from '../../components/common/ConfirmDialog';
import { Input, Textarea, Alert } from '../../components/common/FormField';
import useCrud from '../../hooks/useCrud';
import { deliveryRoutesAPI } from '../../api/endpoints';

const DAYS = [
  { code: 'LUN', label: 'Lunes' },
  { code: 'MAR', label: 'Martes' },
  { code: 'MIE', label: 'Miércoles' },
  { code: 'JUE', label: 'Jueves' },
  { code: 'VIE', label: 'Viernes' },
  { code: 'SAB', label: 'Sábado' },
  { code: 'DOM', label: 'Domingo' },
];

const COLUMNS = [
  { field: 'name', headerName: 'Nombre' },
  { field: 'zone', headerName: 'Zona', render: (r) => r.zone || '—' },
  {
    field: 'delivery_days',
    headerName: 'Días',
    render: (r) => {
      if (!r.delivery_days) return '—';
      const codes = r.delivery_days.split(',').map((c) => c.trim()).filter(Boolean);
      return codes.map((c) => DAYS.find((d) => d.code === c)?.label || c).join(', ');
    },
  },
  { field: 'driver_name', headerName: 'Repartidor', render: (r) => r.driver_name || '—' },
  { field: 'is_active', headerName: 'Activo', render: (r) => (r.is_active ? 'Sí' : 'No') },
];

const EMPTY_FORM = {
  name: '',
  description: '',
  zone: '',
  selectedDays: [],
  is_active: true,
};

export default function RoutesPage() {
  const { rows, loading, handleCreate, handleUpdate, handleDelete } = useCrud(deliveryRoutesAPI);
  const [search, setSearch] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [confirmDelete, setConfirmDelete] = useState(null);

  const filtered = rows.filter((r) =>
    JSON.stringify(r).toLowerCase().includes(search.toLowerCase()),
  );

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setError('');
    setModalOpen(true);
  };

  const openEdit = (row) => {
    setEditing(row);
    setForm({
      name: row.name,
      description: row.description || '',
      zone: row.zone || '',
      selectedDays: row.delivery_days
        ? row.delivery_days.split(',').map((c) => c.trim()).filter(Boolean)
        : [],
      is_active: row.is_active,
    });
    setError('');
    setModalOpen(true);
  };

  const toggleDay = (code) => {
    setForm((f) => {
      const has = f.selectedDays.includes(code);
      return {
        ...f,
        selectedDays: has
          ? f.selectedDays.filter((d) => d !== code)
          : [...f.selectedDays, code],
      };
    });
  };

  const submit = async () => {
    setError('');
    if (!form.name.trim()) {
      setError('El nombre de la ruta es obligatorio.');
      return;
    }
    setSaving(true);
    const payload = {
      name: form.name,
      description: form.description,
      zone: form.zone,
      delivery_days: DAYS
        .filter((d) => form.selectedDays.includes(d.code))
        .map((d) => d.code)
        .join(','),
      is_active: form.is_active,
    };
    try {
      if (editing) await handleUpdate(editing.id, payload);
      else await handleCreate(payload);
      setModalOpen(false);
    } catch (err) {
      const data = err.response?.data;
      const msg = data?.error?.message || data?.detail || JSON.stringify(data || {});
      setError(typeof msg === 'string' ? msg : 'Error al guardar la ruta.');
    }
    setSaving(false);
  };

  return (
    <>
      <PageHeader title="Rutas de Entrega" onAdd={openCreate} addLabel="Nueva Ruta">
        <SearchBar value={search} onChange={setSearch} placeholder="Buscar por nombre o zona..." />
      </PageHeader>

      <DataTable
        columns={COLUMNS}
        rows={filtered}
        loading={loading}
        onEdit={openEdit}
        onDelete={(r) => setConfirmDelete(r)}
      />

      <FormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onSubmit={submit}
        title={editing ? 'Editar Ruta' : 'Nueva Ruta'}
        loading={saving}
      >
        <div className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Input
            label="Nombre de la ruta"
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            placeholder="Ej. Ruta Norte"
          />
          <div className="grid grid-cols-2 gap-4">
            <Input
              label="Zona"
              value={form.zone}
              onChange={(e) => setForm({ ...form, zone: e.target.value })}
              placeholder="Ej. Zona 1, Zona 10..."
            />
            <label className="flex items-end gap-2 pb-2 text-sm text-gray-700">
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              />
              Activa
            </label>
          </div>
          <Textarea
            label="Descripción"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            rows={2}
            placeholder="Notas internas de la ruta (opcional)"
          />
          <div>
            <label className="block text-xs font-semibold text-gray-500 mb-2">
              Días de entrega
            </label>
            <div className="flex flex-wrap gap-2">
              {DAYS.map((d) => {
                const active = form.selectedDays.includes(d.code);
                return (
                  <button
                    key={d.code}
                    type="button"
                    onClick={() => toggleDay(d.code)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                      active
                        ? 'bg-yolk text-charcoal border-yolk'
                        : 'bg-white text-gray-500 border-gray-200 hover:border-yolk'
                    }`}
                  >
                    {d.label}
                  </button>
                );
              })}
            </div>
            <p className="text-[11px] text-gray-400 mt-2">
              Marcá los días en que esta ruta entrega. Se usa de referencia al asignar
              pedidos a la ruta.
            </p>
          </div>
        </div>
      </FormModal>

      {confirmDelete && (
        <ConfirmDialog
          open
          title="Eliminar ruta"
          message={`¿Eliminar la ruta "${confirmDelete.name}"? Los pedidos asociados se mantendrán pero perderán la referencia.`}
          onConfirm={async () => {
            await handleDelete(confirmDelete.id);
            setConfirmDelete(null);
          }}
          onClose={() => setConfirmDelete(null)}
        />
      )}
    </>
  );
}
