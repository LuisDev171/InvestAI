import { Activity, ArrowUpRight, BarChart3, CircleDollarSign, ShieldCheck, Wallet } from 'lucide-react';

const overview = [
  { label: 'Patrimônio acompanhado', value: 'R$ 0,00', detail: 'Conecte ou cadastre uma carteira', icon: Wallet },
  { label: 'Simulações realizadas', value: '0', detail: 'Seus cenários aparecerão aqui', icon: BarChart3 },
  { label: 'Ativos acompanhados', value: '0', detail: 'Monte sua lista de acompanhamento', icon: Activity },
];

export default function App() {
  return (
    <main className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#inicio" aria-label="InvestAI início">
          <span className="brand-mark"><BarChart3 size={21} /></span>
          <span>Invest<span className="brand-accent">AI</span><small>INVESTMENT INTELLIGENCE</small></span>
        </a>
        <div className="nav-label">PLATAFORMA</div>
        <a className="nav-item active" href="#dashboard"><BarChart3 size={17} /> Visão geral</a>
        <a className="nav-item" href="#ativos"><CircleDollarSign size={17} /> Ativos</a>
        <a className="nav-item" href="#comparador"><Activity size={17} /> Comparador</a>
        <a className="nav-item" href="#simulador"><Wallet size={17} /> Simulador</a>
        <div className="sidebar-note"><ShieldCheck size={17} /><span>Dados e simulações serão identificados por fonte e data de referência.</span></div>
        <div className="sidebar-footer">INVESTAI · V0.1.0</div>
      </aside>

      <section className="main-content" id="dashboard">
        <header className="topbar"><span>Plataforma / <strong>Visão geral</strong></span><span className="status"><i /> Ambiente de desenvolvimento</span></header>
        <div className="page-content">
          <section className="welcome-row">
            <div><p className="eyebrow">INVESTMENT INTELLIGENCE PLATFORM</p><h1>Clareza para analisar.<br /><span>Dados para compreender.</span></h1><p className="welcome-copy">Acompanhe indicadores, compare características e explore cenários financeiros com transparência.</p></div>
            <div className="hero-symbol"><BarChart3 size={66} strokeWidth={1.15} /></div>
          </section>

          <section className="metrics-grid" aria-label="Indicadores gerais">
            {overview.map(({ label, value, detail, icon: Icon }) => <article className="metric-card" key={label}><div className="metric-top"><span>{label}</span><Icon size={18} /></div><strong>{value}</strong><small>{detail}</small></article>)}
          </section>

          <section className="content-grid">
            <article className="panel chart-panel"><div className="panel-heading"><div><p className="eyebrow">ACOMPANHAMENTO</p><h2>Evolução patrimonial</h2></div><span className="pill">Sem dados ainda</span></div><div className="empty-chart"><div className="chart-lines"><span /><span /><span /><span /></div><div className="empty-state"><BarChart3 size={30} /><strong>Seu histórico aparecerá aqui</strong><p>Cadastre uma carteira ou crie uma simulação para começar a visualizar cenários.</p></div></div></article>
            <article className="panel insight-panel"><p className="eyebrow">CENTRAL DE ANÁLISE</p><h2>Comece com uma visão organizada</h2><p>O InvestAI está sendo preparado para reunir informações financeiras com metodologia, origem e data de atualização.</p><div className="insight-list"><div><ShieldCheck size={17} /><span>Riscos e limitações explícitos</span></div><div><Activity size={17} /><span>Histórico separado de simulações</span></div><div><ArrowUpRight size={17} /><span>Comparações com critérios transparentes</span></div></div></article>
          </section>
          <footer className="disclaimer">InvestAI é uma plataforma em desenvolvimento. Simulações são hipóteses matemáticas, não previsões ou garantias de retorno. Este painel não constitui recomendação de investimento.</footer>
        </div>
      </section>
    </main>
  );
}
