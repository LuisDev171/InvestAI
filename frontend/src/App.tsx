import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  Activity, ArrowUpRight, BarChart3, Bell, BriefcaseBusiness, Check,
  ChevronDown, Coins, LayoutDashboard, LoaderCircle, LogOut,
  Plus, RefreshCw, Search, ShieldCheck, Trash2, TrendingUp, Wallet,
} from "lucide-react";
import {
  api, ApiError, confirmEmail, login, logout, register, requestPasswordReset, resetPassword, restoreSession,
  type Asset, type Portfolio, type Position, type Transaction, type User, type WatchlistItem,
} from "./lib/api";

type View = "overview" | "portfolios" | "watchlist";
type PortfolioData = { portfolios: Portfolio[]; selected: number | null; positions: Position[]; transactions: Transaction[]; watchlist: WatchlistItem[]; assets: Asset[] };
const initialData: PortfolioData = { portfolios: [], selected: null, positions: [], transactions: [], watchlist: [], assets: [] };

function money(value: number | string, currency = "BRL") {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  return new Intl.NumberFormat("pt-BR", { style: "currency", currency, maximumFractionDigits: 2 }).format(amount);
}
function number(value: string | number) {
  return new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 6 }).format(Number(value));
}
function date(value: string) {
  return new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" }).format(new Date(value));
}
function newIdempotencyKey() {
  return `web-${crypto.randomUUID()}`;
}

function AuthScreen({ onAuthenticated }: { onAuthenticated: (user: User) => void }) {
  const [mode, setMode] = useState<"login" | "register" | "reset">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [resetToken, setResetToken] = useState("");
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const verification = params.get("verify");
    const reset = params.get("reset");
    if (verification) {
      confirmEmail(verification).then(() => setNotice("E-mail confirmado. Agora você pode entrar."))
        .catch(() => setError("O link de confirmação é inválido ou expirou."));
      window.history.replaceState({}, "", window.location.pathname);
    } else if (reset) {
      setResetToken(reset);
      setMode("reset");
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, []);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      if (mode === "reset") {
        await resetPassword(resetToken, password);
        setMode("login"); setPassword(""); setResetToken("");
        setNotice("Senha redefinida. Entre com a nova senha.");
      } else if (mode === "login") {
        const user = await login(email, password);
        onAuthenticated(user);
      } else {
        await register(email, name, password);
        setMode("login");
        setPassword("");
        setNotice("Se a solicitação puder ser processada, você receberá instruções no e-mail informado.");
      }
    } catch (err) { setError(err instanceof Error ? err.message : "Não foi possível autenticar."); }
    finally { setBusy(false); }
  }
  return <main className="auth-shell">
    <section className="auth-art">
      <div className="brand"><span className="brand-mark"><BarChart3 size={22}/></span><span>Invest<span className="accent">AI</span><small>INVESTMENT INTELLIGENCE</small></span></div>
      <div className="auth-message"><span className="eyebrow">ANÁLISE · CONTEXTO · CLAREZA</span><h1>Entenda seus dados.<br/><span>Explore possibilidades.</span></h1><p>Um espaço organizado para acompanhar ativos, registrar cenários simulados e compreender informações financeiras.</p></div>
      <div className="auth-foot"><ShieldCheck size={16}/> Seus recursos pessoais são isolados por conta.</div>
    </section>
    <section className="auth-panel"><form className="auth-card" onSubmit={submit}>
      <span className="eyebrow">{mode === "login" ? "BEM-VINDO DE VOLTA" : mode === "register" ? "CRIE SUA CONTA" : "RECUPERAÇÃO DE ACESSO"}</span>
      <h2>{mode === "login" ? "Acesse o InvestAI" : mode === "register" ? "Comece sua jornada" : "Defina uma nova senha"}</h2>
      <p className="muted">{mode === "login" ? "Entre para acessar suas carteiras e listas." : mode === "register" ? "Sua conta terá carteiras e watchlists privadas." : "Escolha uma senha com pelo menos 12 caracteres."}</p>
      {mode === "register" && <label>Nome de exibição<input required minLength={2} maxLength={120} value={name} onChange={e=>setName(e.target.value)} placeholder="Como podemos chamar você?"/></label>}
      <label>E-mail<input required type="email" autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="voce@exemplo.com"/></label>
      <label>Senha<input required type="password" minLength={mode === "register" ? 12 : 1} maxLength={128} autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={e=>setPassword(e.target.value)} placeholder={mode === "register" ? "Mínimo de 12 caracteres" : "Sua senha"}/></label>
      {error && <div className="alert error" role="alert">{error}</div>}{notice && <div className="alert success" role="status">{notice}</div>}{notice && <div className="alert success" role="status">{notice}</div>}
      <button className="button primary full" disabled={busy}>{busy ? <LoaderCircle className="spin" size={17}/> : null}{mode === "login" ? "Entrar" : mode === "register" ? "Criar conta" : "Redefinir senha"}</button>
      {mode === "login" && <button type="button" className="text-button" onClick={async()=>{setError("");setNotice("");try{await requestPasswordReset(email);setNotice("Se a solicitação puder ser processada, você receberá instruções no e-mail informado.");}catch(err){setError(err instanceof Error?err.message:"Não foi possível processar a solicitação.");}}}>Esqueci minha senha</button>}\n      <button type="button" className="text-button" onClick={()=>{setMode(mode==="login"?"register":"login");setError("");setNotice("");}}>{mode === "login" ? "Ainda não tem conta? Criar conta" : "Já possui uma conta? Entrar"}</button>}
      <p className="legal-note">As operações registradas nesta plataforma são simulações. Nenhuma ordem real é enviada a corretoras.</p>
    </form></section>
  </main>;
}

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [view, setView] = useState<View>("overview");
  const [data, setData] = useState<PortfolioData>(initialData);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [portfolioName, setPortfolioName] = useState("");
  const [portfolioDescription, setPortfolioDescription] = useState("");
  const [showPortfolioForm, setShowPortfolioForm] = useState(false);
  const [assetId, setAssetId] = useState("");
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [quantity, setQuantity] = useState("1");
  const [unitPrice, setUnitPrice] = useState("1");
  const [transactionCurrency, setTransactionCurrency] = useState("BRL");
  const [showTransactionForm, setShowTransactionForm] = useState(false);
  const [search, setSearch] = useState("");
  const pendingTransaction = useRef<{ fingerprint: string; key: string; executedAt: string } | null>(null);

  useEffect(() => {
    restoreSession().then(setUser).catch(()=>setUser(null)).finally(()=>setBooting(false));
  }, []);

  const refreshData = useCallback(async (preferred?: number | null) => {
    if (!user) return;
    setBusy(true); setError("");
    try {
      const [portfolios, watchlist, assets] = await Promise.all([api.portfolios(), api.watchlist(), api.assets()]);
      const selected = preferred === null ? (portfolios.find(p=>p.is_active)?.id ?? null) : preferred ?? data.selected ?? portfolios.find(p=>p.is_active)?.id ?? portfolios[0]?.id ?? null;
      const portfolio = portfolios.find(p=>p.id===selected);
      let positions: Position[] = [];
      let transactions: Transaction[] = [];
      if (portfolio) {
        [positions, transactions] = await Promise.all([api.positions(portfolio.id), api.transactions(portfolio.id)]);
      }
      setData({ portfolios, watchlist, assets: assets.items, selected: portfolio?.id ?? null, positions, transactions });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Falha ao carregar seus dados.");
      if (err instanceof ApiError && err.status === 401) setUser(null);
    } finally { setBusy(false); }
  }, [user, data.selected]);

  useEffect(() => { if (user) void refreshData(); }, [user?.id]); // Load once per authenticated account.

  const selectedPortfolio = data.portfolios.find(p=>p.id===data.selected) ?? null;
  const activePortfolios = data.portfolios.filter(p=>p.is_active);
  const totalOperations = data.transactions.length;
  const cashFlow = data.transactions.reduce((sum, tx)=>sum+(tx.side==="BUY"?1:-1)*Number(tx.quantity)*Number(tx.unit_price),0);
  const filteredWatchlist = data.watchlist.filter(item=>`${item.ticker} ${item.asset_name}`.toLowerCase().includes(search.toLowerCase()));
  const chartPoints = useMemo(() => {
    let running = 0;
    return [...data.transactions].sort((a,b)=>new Date(a.executed_at).getTime()-new Date(b.executed_at).getTime()).map(tx=>{
      running += (tx.side==="BUY"?1:-1)*Number(tx.quantity)*Number(tx.unit_price);
      return { label: new Date(tx.executed_at).toLocaleDateString("pt-BR"), value: Number(running.toFixed(2)) };
    });
  }, [data.transactions]);

  async function createPortfolio(event: FormEvent) {
    event.preventDefault(); if (!portfolioName.trim()) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const created = await api.createPortfolio(portfolioName.trim(), portfolioDescription.trim());
      setPortfolioName(""); setPortfolioDescription(""); setShowPortfolioForm(false);
      await refreshData(created.id); setNotice("Carteira criada com sucesso.");
    } catch(err) { setError(err instanceof Error ? err.message : "Falha ao criar carteira."); }
    finally { setBusy(false); }
  }
  async function createTransaction(event: FormEvent) {
    event.preventDefault(); if (!data.selected || !assetId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const asset = data.assets.find(a=>a.id===Number(assetId));
      if (!asset) throw new Error("Selecione um ativo válido.");
      const fingerprint = JSON.stringify({
        portfolio_id: data.selected, asset_id: asset.id, side, quantity, unit_price: unitPrice, currency: asset.currency,
      });
      if (!pendingTransaction.current || pendingTransaction.current.fingerprint !== fingerprint) {
        pendingTransaction.current = {
          fingerprint, key: newIdempotencyKey(), executedAt: new Date().toISOString(),
        };
      }
      const pending = pendingTransaction.current;
      await api.createTransaction(data.selected, {
        asset_id: asset.id, side, quantity, unit_price: unitPrice,
        currency: asset.currency, idempotency_key: pending.key, executed_at: pending.executedAt,
      });
      pendingTransaction.current = null;
      setShowTransactionForm(false); setQuantity("1"); setUnitPrice("1");
      await refreshData(data.selected); setNotice("Operação simulada registrada.");
    } catch(err) { setError(err instanceof Error ? err.message : "Falha ao registrar operação."); }
    finally { setBusy(false); }
  }
  async function addToWatchlist(id: number) {
    setBusy(true); setError(""); setNotice("");
    try { await api.addWatchlist(id); await refreshData(); setNotice("Ativo adicionado à watchlist."); }
    catch(err) { setError(err instanceof Error ? err.message : "Não foi possível adicionar o ativo."); }
    finally { setBusy(false); }
  }
  async function removeFromWatchlist(id: number) {
    setBusy(true); setError(""); setNotice("");
    try { await api.removeWatchlist(id); await refreshData(); setNotice("Ativo removido da watchlist."); }
    catch(err) { setError(err instanceof Error ? err.message : "Não foi possível remover o ativo."); }
    finally { setBusy(false); }
  }
  async function deactivatePortfolio() {
    if (!data.selected || !window.confirm("Desativar esta carteira? O histórico será preservado.")) return;
    setBusy(true); setError(""); setNotice("");
    try { await api.deactivatePortfolio(data.selected); await refreshData(null); setNotice("Carteira desativada. O histórico foi preservado."); }
    catch(err) { setError(err instanceof Error ? err.message : "Falha ao desativar carteira."); }
    finally { setBusy(false); }
  }
  async function signOut() {
    try { await logout(); } catch { /* The local session is cleared even if the API is unavailable. */ }
    setUser(null); setData(initialData);
  }

  if (booting) return <div className="boot-screen"><LoaderCircle className="spin" size={26}/><span>Preparando seu espaço...</span></div>;
  if (!user) return <AuthScreen onAuthenticated={setUser}/>;

  const navItems: { id: View; label: string; icon: typeof LayoutDashboard }[] = [
    { id: "overview", label: "Visão geral", icon: LayoutDashboard },
    { id: "portfolios", label: "Minhas carteiras", icon: BriefcaseBusiness },
    { id: "watchlist", label: "Watchlist", icon: Bell },
  ];

  return <main className="app-shell">
    <aside className="sidebar">
      <a className="brand" href="#inicio"><span className="brand-mark"><BarChart3 size={21}/></span><span>Invest<span className="accent">AI</span><small>INVESTMENT INTELLIGENCE</small></span></a>
      <span className="nav-label">ESPAÇO PESSOAL</span>
      {navItems.map(item=><button key={item.id} className={`nav-item ${view===item.id?"active":""}`} onClick={()=>setView(item.id)}><item.icon size={17}/>{item.label}</button>)}
      <div className="sidebar-note"><ShieldCheck size={17}/><span>Seus dados pessoais são separados por conta. Operações são apenas simulações.</span></div>
      <div className="sidebar-user"><span className="avatar">{user.display_name.slice(0,1).toUpperCase()}</span><span><strong>{user.display_name}</strong><small>{user.role==="ADMIN"?"Administrador":"Conta pessoal"}</small></span><button title="Sair" onClick={signOut}><LogOut size={16}/></button></div>
    </aside>
    <section className="main-content">
      <header className="topbar"><span>InvestAI <b>/</b> {navItems.find(n=>n.id===view)?.label}</span><div className="top-actions"><span className="status"><i/> Ambiente de desenvolvimento</span><button className="icon-button" onClick={()=>void refreshData()} title="Atualizar dados" disabled={busy}><RefreshCw size={16}/></button></div></header>
      <div className="page-content">
        <div className="page-heading"><div><p className="eyebrow">INVESTMENT INTELLIGENCE PLATFORM</p><h1>{view==="overview"?"Seu panorama financeiro":view==="portfolios"?"Minhas carteiras":"Ativos em acompanhamento"}</h1><p className="muted">{view==="overview"?"Acompanhe registros simulados e organize seus ativos.":view==="portfolios"?"Gerencie carteiras e registre operações sem movimentação real.":"Reúna ativos que deseja acompanhar em um só lugar."}</p></div>{view==="portfolios"&&<button className="button primary" onClick={()=>setShowPortfolioForm(!showPortfolioForm)}><Plus size={16}/> Nova carteira</button>}</div>
        {error&&<div className="alert error" role="alert">{error}</div>}{notice&&<div className="alert success" role="status"><Check size={16}/>{notice}</div>}
        {busy&&<div className="loading-line"><LoaderCircle className="spin" size={15}/> Sincronizando com a API...</div>}

        {view==="overview"&&<>
          <section className="metrics-grid">
            <article className="metric-card"><div className="metric-top">Carteiras ativas<Wallet size={18}/></div><strong>{activePortfolios.length}</strong><small>Organização pessoal</small></article>
            <article className="metric-card"><div className="metric-top">Operações na carteira<Activity size={18}/></div><strong>{totalOperations}</strong><small>Compras e vendas simuladas</small></article>
            <article className="metric-card"><div className="metric-top">Ativos acompanhados<TrendingUp size={18}/></div><strong>{data.watchlist.length}</strong><small>Na sua watchlist</small></article>
            <article className="metric-card"><div className="metric-top">Fluxo líquido simulado<Coins size={18}/></div><strong className="metric-value">{money(cashFlow)}</strong><small>Compras menos vendas registradas</small></article>
          </section>
          <section className="dashboard-grid">
            <article className="panel">
              <div className="panel-heading"><div><p className="eyebrow">CARTEIRA SELECIONADA</p><h2>{selectedPortfolio?.name??"Nenhuma carteira selecionada"}</h2></div><button className="button subtle" onClick={()=>setView("portfolios")}>Ver carteiras <ArrowUpRight size={15}/></button></div>
              {selectedPortfolio?<><div className="position-list">{data.positions.slice(0,5).map(p=><div className="position-row" key={p.asset_id}><div className="asset-avatar">{p.ticker.slice(0,2)}</div><span className="asset-info"><strong>{p.ticker}</strong><small>{p.asset_name}</small></span><span className="position-number">{number(p.quantity)} <small>un.</small></span><span className="position-cash">{money(p.net_cash_flow,p.currency)}</span></div>)}</div>{data.positions.length===0&&<div className="empty-state"><BriefcaseBusiness size={25}/><strong>Esta carteira ainda não tem posições</strong><p>Registre uma operação simulada para começar.</p><button className="button primary" onClick={()=>{setView("portfolios");setShowTransactionForm(true)}}>Registrar operação</button></div>}</>:<div className="empty-state"><Wallet size={26}/><strong>Crie sua primeira carteira</strong><p>Organize registros simulados e acompanhe suas posições.</p><button className="button primary" onClick={()=>{setView("portfolios");setShowPortfolioForm(true)}}><Plus size={15}/> Criar carteira</button></div>}
            </article>
            <article className="panel"><div className="panel-heading"><div><p className="eyebrow">ACOMPANHAMENTO</p><h2>Watchlist</h2></div><button className="button subtle" onClick={()=>setView("watchlist")}>Ver lista <ArrowUpRight size={15}/></button></div>
              {data.watchlist.slice(0,5).map(item=><div className="compact-row" key={item.id}><span className="asset-avatar">{item.ticker.slice(0,2)}</span><span><strong>{item.ticker}</strong><small>{item.asset_name}</small></span><span className="tag">{item.currency}</span></div>)}
              {data.watchlist.length===0&&<div className="empty-mini"><Bell size={20}/><span>Nenhum ativo acompanhado ainda.</span></div>}
            </article>
          </section>
          <section className="panel"><div className="panel-heading"><div><p className="eyebrow">HISTÓRICO</p><h2>Fluxo líquido das operações</h2><p className="muted small">Valor acumulado de compras menos vendas, conforme os preços informados no registro. Não representa rentabilidade.</p></div></div>
            {chartPoints.length>0?<div className="ledger-chart"><div className="chart-axis"><span>{money(Math.max(...chartPoints.map(p=>p.value)))}</span><span>{money(Math.min(...chartPoints.map(p=>p.value)))}</span></div><div className="chart-bars">{chartPoints.slice(-24).map((point,i)=><div className="chart-column" key={i} title={`${point.label}: ${money(point.value)}`}><span className={point.value < 0 ? "negative" : "positive"} style={{height:`${Math.max(5,Math.abs(point.value)/(Math.max(1,...chartPoints.map(p=>Math.abs(p.value)))*100)*100)}%`}}/><small>{point.label}</small></div>)}</div></div>:<div className="empty-chart"><Activity size={25}/><strong>O gráfico aparecerá após as primeiras operações</strong><p>Os valores exibidos serão fluxo líquido registrado, não valorização de mercado.</p></div>}
          </section>
        </>}

        {view==="portfolios"&&<>
          {showPortfolioForm&&<form className="panel form-panel" onSubmit={createPortfolio}><div className="panel-heading"><h2>Criar carteira</h2><button type="button" className="icon-button" onClick={()=>setShowPortfolioForm(false)}>×</button></div><div className="form-grid"><label>Nome da carteira<input required maxLength={80} value={portfolioName} onChange={e=>setPortfolioName(e.target.value)} placeholder="Ex.: Estudos de longo prazo"/></label><label>Descrição (opcional)<input maxLength={2000} value={portfolioDescription} onChange={e=>setPortfolioDescription(e.target.value)} placeholder="Objetivo ou observações"/></label></div><button className="button primary" disabled={busy}>Salvar carteira</button></form>}
          <div className="portfolio-layout"><div className="portfolio-list panel"><div className="panel-heading"><h2>Suas carteiras</h2><span className="tag">{data.portfolios.length} total</span></div>{data.portfolios.map(p=><button className={`portfolio-option ${data.selected===p.id?"selected":""}`} key={p.id} onClick={()=>void refreshData(p.id)}><span className="portfolio-symbol"><BriefcaseBusiness size={18}/></span><span><strong>{p.name}</strong><small>{p.is_active?"Ativa":"Desativada"}</small></span><ChevronDown size={15}/></button>)}{data.portfolios.length===0&&<div className="empty-mini">Você ainda não criou uma carteira.</div>}</div>
            <div className="portfolio-detail panel">{selectedPortfolio?<><div className="panel-heading"><div><p className="eyebrow">CARTEIRA SIMULADA</p><h2>{selectedPortfolio.name}</h2></div><div className="inline-actions">{selectedPortfolio.is_active&&<button className="button primary" onClick={()=>setShowTransactionForm(!showTransactionForm)}><Plus size={15}/> Nova operação</button>}{selectedPortfolio.is_active&&<button className="icon-button danger" title="Desativar carteira" onClick={()=>void deactivatePortfolio()}><Trash2 size={16}/></button>}</div></div>
              {showTransactionForm&&<form className="transaction-form" onSubmit={createTransaction}><h3>Registrar operação simulada</h3><div className="form-grid three"><label>Ativo<select required value={assetId} onChange={e=>{setAssetId(e.target.value);const a=data.assets.find(x=>x.id===Number(e.target.value));if(a)setTransactionCurrency(a.currency);}}><option value="">Selecione um ativo</option>{data.assets.map(a=><option key={a.id} value={a.id}>{a.ticker} · {a.name}</option>)}</select></label><label>Tipo<select value={side} onChange={e=>setSide(e.target.value as "BUY"|"SELL")}><option value="BUY">Compra</option><option value="SELL">Venda</option></select></label><label>Quantidade<input required type="number" min="0.0000000001" step="any" value={quantity} onChange={e=>setQuantity(e.target.value)}/></label><label>Preço unitário<input required type="number" min="0.0000000001" step="any" value={unitPrice} onChange={e=>setUnitPrice(e.target.value)}/></label><label>Moeda<input readOnly value={transactionCurrency}/></label></div><div className="form-actions"><button type="button" className="button subtle" onClick={()=>setShowTransactionForm(false)}>Cancelar</button><button className="button primary" disabled={busy||!assetId||data.assets.length===0}>Registrar operação</button></div><p className="legal-note">Preço e data são informados para fins de simulação. Nenhuma ordem será enviada ao mercado.</p>{data.assets.length===0&&<p className="alert error">O catálogo não possui ativos disponíveis. Um administrador precisa cadastrar ativos antes de registrar operações.</p>}</form>}
              <div className="section-title"><h3>Posições</h3><span className="tag">{data.positions.length} ativos</span></div><div className="table-wrap"><table><thead><tr><th>Ativo</th><th>Quantidade líquida</th><th>Fluxo líquido</th></tr></thead><tbody>{data.positions.map(p=><tr key={p.asset_id}><td><strong>{p.ticker}</strong><small>{p.asset_name}</small></td><td>{number(p.quantity)}</td><td>{money(p.net_cash_flow,p.currency)}</td></tr>)}</tbody></table>{data.positions.length===0&&<div className="empty-mini">Nenhuma posição registrada nesta carteira.</div>}</div>
              <div className="section-title"><h3>Histórico de operações</h3><span className="tag">{data.transactions.length} registros</span></div><div className="table-wrap"><table><thead><tr><th>Tipo / Ativo</th><th>Quantidade</th><th>Preço</th><th>Data</th></tr></thead><tbody>{data.transactions.map(tx=>{const a=data.assets.find(x=>x.id===tx.asset_id);return <tr key={tx.id}><td><span className={`side-pill ${tx.side.toLowerCase()}`}>{tx.side==="BUY"?"Compra":"Venda"}</span><strong>{a?.ticker??`Ativo #${tx.asset_id}`}</strong></td><td>{number(tx.quantity)}</td><td>{money(tx.unit_price,tx.currency)}</td><td>{date(tx.executed_at)}</td></tr>})}</tbody></table>{data.transactions.length===0&&<div className="empty-mini">O histórico aparecerá após o primeiro registro.</div>}</div>
            </>:<div className="empty-state"><BriefcaseBusiness size={28}/><strong>Selecione ou crie uma carteira</strong><p>Os detalhes e operações aparecerão aqui.</p></div>}</div>
          </div>
        </>}

        {view==="watchlist"&&<section className="panel"><div className="panel-heading"><div><p className="eyebrow">LISTA PESSOAL</p><h2>Ativos acompanhados</h2><p className="muted small">Esta lista organiza ativos; não contém recomendações ou cotações em tempo real.</p></div><span className="tag">{data.watchlist.length} itens</span></div>
          <div className="watchlist-toolbar"><div className="search-field"><Search size={16}/><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Buscar na sua watchlist"/></div><label className="add-asset"><span>Adicionar ativo</span><select value="" onChange={e=>{if(e.target.value)void addToWatchlist(Number(e.target.value));}}><option value="">Selecionar do catálogo...</option>{data.assets.filter(a=>a.is_active&&!data.watchlist.some(w=>w.asset_id===a.id)).map(a=><option key={a.id} value={a.id}>{a.ticker} · {a.name}</option>)}</select></label></div>
          <div className="watchlist-grid">{filteredWatchlist.map(item=><article className="watch-card" key={item.id}><div className="asset-avatar large">{item.ticker.slice(0,2)}</div><div className="watch-main"><strong>{item.ticker}</strong><span>{item.asset_name}</span><small>{item.asset_class} · {item.currency}</small></div><button className="icon-button danger" title={`Remover ${item.ticker}`} onClick={()=>void removeFromWatchlist(item.asset_id)}><Trash2 size={16}/></button></article>)}</div>
          {filteredWatchlist.length===0&&<div className="empty-state"><Bell size={27}/><strong>{data.watchlist.length===0?"Sua watchlist está vazia":"Nenhum resultado encontrado"}</strong><p>Adicione ativos do catálogo para organizar seu acompanhamento.</p></div>}
        </section>}
        <footer className="disclaimer"><ShieldCheck size={14}/> InvestAI é uma plataforma em desenvolvimento. Operações e fluxos são simulações baseadas nos dados informados pelo usuário; não representam rentabilidade, previsões ou recomendações de investimento.</footer>
      </div>
    </section>
  </main>;
}

export default App;
