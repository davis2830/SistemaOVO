import { useState } from 'react';
import PageHeader from '../../components/common/PageHeader';
import SearchBar from '../../components/common/SearchBar';
import DataTable from '../../components/common/DataTable';
import FormModal from '../../components/common/FormModal';
import ConfirmDialog from '../../components/common/ConfirmDialog';
import { Input, Select, Alert } from '../../components/common/FormField';
import useCrud from '../../hooks/useCrud';
import { usersAPI, rolesAPI } from '../../api/endpoints';

const COLUMNS = [
  { field: 'username', headerName: 'Usuario', width: 140 },
  {
    field: 'full_name',
    headerName: 'Nombre',
    render: (r) => `${r.first_name || ''} ${r.last_name || ''}`.trim() || '—',
  },
  { field: 'email', headerName: 'Email' },
  {
    field: 'role_name',
    headerName: 'Rol',
    render: (r) => r.role_name || '—',
  },
  {
    field: 'is_active',
    headerName: 'Activo',
    render: (r) => (r.is_active ? 'Sí' : 'No'),
  },
  {
    field: 'last_login',
    headerName: 'Último ingreso',
    render: (r) => (r.last_login ? new Date(r.last_login).toLocaleString() : '—'),
  },
];

const EMPTY_USER = {
  username: '',
  email: '',
  first_name: '',
  last_name: '',
  role: '',
  password: '',
  is_active: true,
};

export default function UsersPage() {
  const users = useCrud(usersAPI);
  const roles = useCrud(rolesAPI);
  const [search, setSearch] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_USER);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [confirmDeactivate, setConfirmDeactivate] = useState(null);

  const filtered = users.rows.filter((u) => {
    const q = search.toLowerCase();
    return (
      u.username?.toLowerCase().includes(q) ||
      u.email?.toLowerCase().includes(q) ||
      u.role_name?.toLowerCase().includes(q) ||
      `${u.first_name || ''} ${u.last_name || ''}`.toLowerCase().includes(q)
    );
  });

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_USER);
    setError('');
    setModalOpen(true);
  };

  const openEdit = (row) => {
    setEditing(row);
    setForm({
      username: row.username,
      email: row.email,
      first_name: row.first_name || '',
      last_name: row.last_name || '',
      role: row.role || '',
      password: '',
      is_active: row.is_active,
    });
    setError('');
    setModalOpen(true);
  };

  const submit = async () => {
    setError('');
    if (!form.username.trim() || !form.email.trim()) {
      setError('Usuario y email son obligatorios.');
      return;
    }
    if (!editing && (!form.password || form.password.length < 8)) {
      setError('La contraseña inicial debe tener al menos 8 caracteres.');
      return;
    }
    setSaving(true);
    try {
      if (editing) {
        const payload = {
          username: form.username,
          email: form.email,
          first_name: form.first_name,
          last_name: form.last_name,
          role: form.role || null,
          is_active: form.is_active,
        };
        await users.handleUpdate(editing.id, payload);
      } else {
        const payload = {
          username: form.username,
          email: form.email,
          first_name: form.first_name,
          last_name: form.last_name,
          password: form.password,
          role: form.role || null,
        };
        await users.handleCreate(payload);
      }
      setModalOpen(false);
    } catch (err) {
      const data = err.response?.data;
      const msg = data?.error?.message || data?.detail || JSON.stringify(data || {});
      setError(typeof msg === 'string' ? msg : 'Error al guardar el usuario.');
    }
    setSaving(false);
  };

  const selectedRole = roles.rows.find((r) => r.id === form.role);

  return (
    <>
      <PageHeader title="Usuarios y Roles" onAdd={openCreate} addLabel="Nuevo Usuario">
        <SearchBar value={search} onChange={setSearch} placeholder="Buscar usuario, email o rol..." />
      </PageHeader>

      <DataTable
        columns={COLUMNS}
        rows={filtered}
        loading={users.loading}
        onEdit={openEdit}
        onDelete={(r) => setConfirmDeactivate(r)}
      />

      <FormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onSubmit={submit}
        title={editing ? `Editar Usuario · ${editing.username}` : 'Nuevo Usuario'}
        loading={saving}
      >
        <div className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <div className="grid grid-cols-2 gap-4">
            <Input
              label="Usuario"
              required
              value={form.username}
              onChange={(e) => setForm({ ...form, username: e.target.value })}
              disabled={!!editing}
              placeholder="ej. jperez"
            />
            <Input
              label="Email"
              required
              type="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder="usuario@empresa.com"
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <Input
              label="Nombre"
              value={form.first_name}
              onChange={(e) => setForm({ ...form, first_name: e.target.value })}
            />
            <Input
              label="Apellido"
              value={form.last_name}
              onChange={(e) => setForm({ ...form, last_name: e.target.value })}
            />
          </div>
          <div>
            <Select
              label="Rol"
              value={form.role || ''}
              onChange={(e) => setForm({ ...form, role: e.target.value })}
            >
              <option value="">— Sin rol —</option>
              {roles.rows.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </Select>
            {selectedRole && (
              <div className="mt-2 px-3 py-2 rounded-lg bg-eggshell text-xs text-gray-600">
                <p className="font-medium text-charcoal mb-1">{selectedRole.name}</p>
                <p className="text-gray-500">{selectedRole.description || 'Sin descripción.'}</p>
                {selectedRole.permissions?.length > 0 && (
                  <p className="mt-1 text-[11px] text-gray-400">
                    {selectedRole.permissions.length} permisos asignados
                  </p>
                )}
              </div>
            )}
            <p className="text-[11px] text-gray-400 mt-1">
              Los roles disponibles son los que el sistema tenga creados (Admin, Vendedor,
              Bodeguero, Contador). Para agregar nuevos roles o cambiar permisos, contactá a un
              administrador.
            </p>
          </div>
          {!editing ? (
            <Input
              label="Contraseña inicial"
              required
              type="password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              placeholder="Mínimo 8 caracteres"
            />
          ) : (
            <label className="flex items-center gap-2 text-sm text-gray-700">
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              />
              Usuario activo
            </label>
          )}
        </div>
      </FormModal>

      {confirmDeactivate && (
        <ConfirmDialog
          open
          title="Desactivar usuario"
          message={`¿Desactivar al usuario "${confirmDeactivate.username}"? No podrá iniciar sesión hasta reactivarlo.`}
          onConfirm={async () => {
            await users.handleDelete(confirmDeactivate.id);
            setConfirmDeactivate(null);
          }}
          onClose={() => setConfirmDeactivate(null)}
        />
      )}
    </>
  );
}
