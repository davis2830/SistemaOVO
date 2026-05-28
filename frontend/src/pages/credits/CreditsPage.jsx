import { useMemo, useState } from 'react';
import PageHeader from '../../components/common/PageHeader';
import SearchBar from '../../components/common/SearchBar';
import DataTable from '../../components/common/DataTable';
import FormModal from '../../components/common/FormModal';
import StatusBadge from '../../components/common/StatusBadge';
import { Input, Select, Tabs, Alert } from '../../components/common/FormField';
import useCrud from '../../hooks/useCrud';
import { creditAccountsAPI, creditTransactionsAPI, clientsAPI } from '../../api/endpoints';

const Q = (n) => `Q ${Number(n || 0).toFixed(2)}`;

const renderBalance = (row) => {
  const status = row.balance_status || (row.current_balance > 0 ? 'PENDING' : row.current_balance < 0 ? 'IN_FAVOR' : 'SETTLED');
  const absolute = Math.abs(Number(row.current_balance || 0));
  if (status === 'IN_FAVOR') return <span className="text-green-700 font-semibold">{Q(absolute)} a favor</span>;
  if (status === 'SETTLED') return <span className="text-gray-500">Al día</span>;
  return <span className="text-red-700 font-semibold">{Q(absolute)} pendiente</span>;
};

const renderUtilization = (row) => {
  const balance = Number(row.current_balance || 0);
  if (balance <= 0) return <span className="text-gray-400">—</span>;
  const pct = Math.min(Number(row.utilization_pct || 0), 100);
  const color = pct >= 90 ? 'text-red-700' : pct >= 70 ? 'text-amber-600' : 'text-green-700';
  return <span className={`font-semibold ${color}`}>{pct.toFixed(1)}%</span>;
};

const renderAvailable = (row) => {
  const balance = Number(row.current_balance || 0);
  const limit = Number(row.credit_limit || 0);
  if (balance < 0) {
    return (
      <span>
        {Q(limit + Math.abs(balance))}
        <span className="text-xs text-gray-400 ml-1">(incl. saldo a favor)</span>
      </span>
    );
  }
  return Q(row.available_credit);
};

const ACCOUNT_COLUMNS = [
  { field: 'client_name', headerName: 'Cliente' },
  { field: 'client_nit', headerName: 'NIT' },
  { field: 'client_type', headerName: 'Tipo', render: (r) => r.client_type || '—' },
  { field: 'credit_limit', headerName: 'Límite', render: (r) => Q(r.credit_limit) },
  { field: 'current_balance', headerName: 'Saldo', render: renderBalance },
  { field: 'available_credit', headerName: 'Disponible', render: renderAvailable },
  { field: 'utilization_pct', headerName: 'Uso', render: renderUtilization },
  {
    field: 'allow_credit_overrun',
    headerName: 'Excede límite',
    render: (r) => (r.allow_credit_overrun ? <span className="text-amber-600">Sí</span> : 'No'),
  },
  { field: 'is_active', headerName: 'Activa', render: (r) => (r.is_active ? 'Sí' : 'No') },
];

const TX_COLUMNS = [
  { field: 'client_name', headerName: 'Cliente' },
  { field: 'transaction_type', headerName: 'Tipo', render: (r) => <StatusBadge status={r.transaction_type} /> },
  { field: 'amount', headerName: 'Monto', render: (r) => Q(r.amount) },
  { field: 'balance_after', headerName: 'Saldo Después', render: (r) => Q(r.balance_after) },
  { field: 'payment_method', headerName: 'Método', render: (r) => r.payment_method || '—' },
  { field: 'reference_number', headerName: 'Referencia', render: (r) => r.reference_number || '—' },
  { field: 'created_at', headerName: 'Fecha', render: (r) => new Date(r.created_at).toLocaleString() },
];

const EMPTY_ACCOUNT = { client: '', credit_limit: '', allow_credit_overrun: false };
const EMPTY_PAYMENT = {
  account: '', amount: '', payment_method: 'EFECTIVO',
  reference_number: '', notes: '', allow_overpayment: false,
};
const PAYMENT_METHODS = ['EFECTIVO', 'CHEQUE', 'TRANSFERENCIA', 'DEPOSITO'];

export default function CreditsPage() {
  const [tab, setTab] = useState(0);
  const [search, setSearch] = useState('');
  const accounts = useCrud(creditAccountsAPI);
  const transactions = useCrud(creditTransactionsAPI, { autoLoad: false });
  const clients = useCrud(clientsAPI);

  const [accModal, setAccModal] = useState(false);
  const [accForm, setAccForm] = useState(EMPTY_ACCOUNT);
  const [payModal, setPayModal] = useState(false);
  const [payForm, setPayForm] = useState(EMPTY_PAYMENT);
  const [activeAccount, setActiveAccount] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const creditClients = useMemo(() => {
    const accountedClientIds = new Set(accounts.rows.map((a) => a.client));
    return clients.rows.filter(
      (c) => c.client_type === 'CREDITO' && !accountedClientIds.has(c.id),
    );
  }, [clients.rows, accounts.rows]);

  const openCreateAccount = () => { setAccForm(EMPTY_ACCOUNT); setError(''); setAccModal(true); };
  const submitAccount = async () => {
    setSaving(true); setError('');
    try {
      await accounts.handleCreate({
        client: accForm.client,
        credit_limit: parseFloat(accForm.credit_limit),
        allow_credit_overrun: Boolean(accForm.allow_credit_overrun),
      });
      setAccModal(false);
    } catch (err) {
      const msg = err.response?.data?.error?.message
        || err.response?.data?.client?.[0]
        || err.response?.data?.detail
        || 'Error al crear cuenta';
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg));
    }
    setSaving(false);
  };

  const openPayment = (acc) => {
    setActiveAccount(acc);
    setPayForm({ ...EMPTY_PAYMENT, account: acc.id });
    setError('');
    setPayModal(true);
  };
  const submitPayment = async () => {
    setSaving(true); setError('');
    try {
      await creditAccountsAPI.payment({
        account: payForm.account,
        amount: parseFloat(payForm.amount),
        payment_method: payForm.payment_method,
        reference_number: payForm.reference_number,
        notes: payForm.notes,
        allow_overpayment: payForm.allow_overpayment,
      });
      accounts.refresh();
      setPayModal(false);
    } catch (err) {
      const msg = err.response?.data?.error?.message || err.response?.data?.detail || 'Error al registrar pago';
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg));
    }
    setSaving(false);
  };

  const handleTabChange = (i) => {
    setTab(i);
    if (i === 1) transactions.refresh();
  };

  const filter = (rows) => rows.filter((r) =>
    JSON.stringify(r).toLowerCase().includes(search.toLowerCase()),
  );

  const currentBalance = Number(activeAccount?.current_balance || 0);
  const paymentAmount = parseFloat(payForm.amount) || 0;
  const hasDebt = currentBalance > 0;
  const isOverpayment = paymentAmount > currentBalance && hasDebt;
  const canSubmitPayment = hasDebt && paymentAmount > 0 && (!isOverpayment || payForm.allow_overpayment);

  return (
    <>
      <PageHeader
        title="Créditos"
        onAdd={tab === 0 ? openCreateAccount : undefined}
        addLabel="Nueva Cuenta"
      >
        <SearchBar value={search} onChange={setSearch} />
      </PageHeader>

      <Tabs tabs={['Cuentas', 'Transacciones']} active={tab} onChange={handleTabChange} />

      {tab === 0 && (
        <>
          <DataTable
            columns={ACCOUNT_COLUMNS}
            rows={filter(accounts.rows)}
            loading={accounts.loading}
            actions={[{
              label: 'Registrar Pago',
              onClick: openPayment,
              color: 'success',
              show: (r) => Number(r.current_balance || 0) > 0,
            }]}
          />

          <FormModal open={accModal} onClose={() => setAccModal(false)} onSubmit={submitAccount}
            title="Nueva Cuenta de Crédito" loading={saving}>
            <div className="space-y-4">
              {error && <Alert>{error}</Alert>}
              {creditClients.length === 0 && (
                <Alert type="info">
                  No hay clientes con tipo CRÉDITO sin cuenta. Cree o edite un cliente con
                  <code className="mx-1 px-1 bg-gray-100 rounded">client_type=CRÉDITO</code>
                  antes de habilitar crédito.
                </Alert>
              )}
              <Select label="Cliente" required value={accForm.client}
                onChange={(e) => setAccForm({ ...accForm, client: e.target.value })}>
                <option value="">— Seleccionar —</option>
                {creditClients.map((c) => (
                  <option key={c.id} value={c.id}>{c.name} ({c.nit})</option>
                ))}
              </Select>
              <Input
                label="Límite de Crédito (Q)" required type="number" step="0.01" min="0"
                value={accForm.credit_limit}
                onChange={(e) => setAccForm({ ...accForm, credit_limit: e.target.value })}
              />
              <label className="flex items-center gap-2 text-sm text-gray-700">
                <input
                  type="checkbox"
                  checked={accForm.allow_credit_overrun}
                  onChange={(e) => setAccForm({ ...accForm, allow_credit_overrun: e.target.checked })}
                />
                <span>
                  Permitir exceder el límite (decisión admin — el pedido pasará aunque sobrepase)
                </span>
              </label>
            </div>
          </FormModal>

          <FormModal open={payModal} onClose={() => setPayModal(false)}
            onSubmit={canSubmitPayment ? submitPayment : undefined}
            submitLabel={canSubmitPayment ? 'Registrar Pago' : ''}
            title="Registrar Pago" loading={saving}>
            <div className="space-y-4">
              {error && <Alert>{error}</Alert>}
              {activeAccount && (
                <div className="rounded-xl bg-gray-50 px-4 py-3 text-sm">
                  <div className="flex justify-between">
                    <span className="text-gray-500">Cliente</span>
                    <span className="font-medium">{activeAccount.client_name}</span>
                  </div>
                  <div className="flex justify-between mt-1">
                    <span className="text-gray-500">Saldo actual</span>
                    <span>{renderBalance(activeAccount)}</span>
                  </div>
                  <div className="flex justify-between mt-1">
                    <span className="text-gray-500">Límite</span>
                    <span>{Q(activeAccount.credit_limit)}</span>
                  </div>
                </div>
              )}
              {!hasDebt && (
                <Alert type="info">
                  Este cliente no tiene saldo pendiente. No se pueden registrar pagos.
                </Alert>
              )}
              <Input
                label="Monto (Q)" required type="number" step="0.01" min="0.01"
                disabled={!hasDebt}
                value={payForm.amount}
                onChange={(e) => setPayForm({ ...payForm, amount: e.target.value })}
              />
              {isOverpayment && (
                <Alert type="warning">
                  El monto ({Q(paymentAmount)}) excede el saldo pendiente ({Q(currentBalance)}).
                  Confirme para generar saldo a favor de {Q(paymentAmount - currentBalance)}.
                </Alert>
              )}
              {isOverpayment && (
                <label className="flex items-center gap-2 text-sm text-gray-700">
                  <input
                    type="checkbox"
                    checked={payForm.allow_overpayment}
                    onChange={(e) => setPayForm({ ...payForm, allow_overpayment: e.target.checked })}
                  />
                  <span>Confirmo el sobrepago y la creación de saldo a favor</span>
                </label>
              )}
              <Select label="Método de Pago" value={payForm.payment_method}
                onChange={(e) => setPayForm({ ...payForm, payment_method: e.target.value })}
                disabled={!hasDebt}>
                {PAYMENT_METHODS.map((m) => <option key={m} value={m}>{m}</option>)}
              </Select>
              <Input label="Número de Referencia" value={payForm.reference_number}
                onChange={(e) => setPayForm({ ...payForm, reference_number: e.target.value })}
                disabled={!hasDebt} />
              <Input label="Notas" value={payForm.notes}
                onChange={(e) => setPayForm({ ...payForm, notes: e.target.value })}
                disabled={!hasDebt} />
            </div>
          </FormModal>
        </>
      )}

      {tab === 1 && (
        <DataTable columns={TX_COLUMNS} rows={filter(transactions.rows)} loading={transactions.loading} />
      )}
    </>
  );
}
