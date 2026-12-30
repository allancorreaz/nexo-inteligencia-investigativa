import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle, BarChart3, Bot, Building2, Database, FileSearch,
  Landmark, LayoutDashboard, LogIn, LogOut, Scale, Search, ShieldCheck,
  Sparkles, Users, Wallet,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { CookieBanner, LegalLinks, LegalPage, currentLegalDoc } from "@/components/legal";
import { LEGAL_VERSION, recordLegalAccept } from "@/lib/consent";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import {
  API_BASE, ApiError, api, getToken, setToken,
  type AlertItem, type DashboardCounts, type Series, type StatsOverview,
} from "@/lib/api";

const MODULES = [
  { name: "Executivo federal", desc: "Presidente, vice, ministros, gabinetes e equipes.", term: "ministro", icon: Landmark },
  { name: "Legislativo federal", desc: "Deputados, senadores e presidentes das Casas.", term: "deputado", icon: Users },
  { name: "Judiciário e STF", desc: "Ministros do STF e presidentes de tribunais.", term: "STF", icon: Scale },
  { name: "Estados", desc: "Governadores, vices, secretários e deputados estaduais.", term: "governador", icon: Building2 },
  { name: "Municípios", desc: "Prefeitos, vices e vereadores de todo o país.", term: "prefeito", icon: Building2 },
  { name: "Partidos", desc: "Partidos, presidentes e dirigentes partidários.", term: "partido", icon: Users },
  { name: "Casos e investigações", desc: "Sob investigação, arquivados, não provados, absolvidos ou condenados — sempre com status e fonte.", term: "investigação", icon: FileSearch },
  { name: "Empresas e contratos", desc: "Fornecedores, sócios e contratos públicos.", term: "empresa", icon: Wallet },
];

function BarChart({ title, data, empty }: { title: string; data?: Series; empty: string }) {
  const max = Math.max(1, ...(data ?? []).map((d) => d.value));
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">{title}</CardTitle></CardHeader>
      <CardContent>
        {!data?.length ? (
          <p className="text-sm text-muted-foreground">{empty}</p>
        ) : (
          <div className="space-y-2">
            {data.slice(0, 8).map((d) => (
              <div key={d.label} className="grid grid-cols-[9rem_1fr_3rem] items-center gap-2 text-sm">
                <span className="truncate" title={d.label}>{d.label}</span>
                <div className="h-2.5 overflow-hidden rounded-full bg-secondary">
                  <div className="h-full rounded-full bg-gradient-to-r from-blue-500 to-violet-500"
                    style={{ width: `${Math.max(4, (d.value / max) * 100)}%` }} />
                </div>
                <span className="text-right tabular-nums">{d.value.toLocaleString("pt-BR")}</span>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function MoneyTable({ title, rows, empty }: {
  title: string;
  rows?: { label: string; value: number; change_pct?: number | null }[];
  empty: string;
}) {
  return (
    <Card>
      <CardHeader><CardTitle className="text-base">{title}</CardTitle></CardHeader>
      <CardContent>
        {!rows?.length ? <p className="text-sm text-muted-foreground">{empty}</p> : (
          <table className="w-full text-sm">
            <thead><tr className="border-b text-left text-muted-foreground">
              <th className="py-2">Partido/ano</th><th className="py-2 text-right">Total</th><th className="py-2 text-right">Variação</th>
            </tr></thead>
            <tbody>
              {rows.slice(0, 10).map((r) => (
                <tr key={r.label} className="border-b border-border/50">
                  <td className="py-2">{r.label}</td>
                  <td className="py-2 text-right tabular-nums">
                    {r.value.toLocaleString("pt-BR", { style: "currency", currency: "BRL" })}
                  </td>
                  <td className="py-2 text-right tabular-nums">
                    {r.change_pct == null ? "—" : `${r.change_pct > 0 ? "+" : ""}${r.change_pct.toFixed(1)}%`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
  );
}

export default function App() {
  const [token, setTokenState] = useState<string | null>(getToken());
  const [counts, setCounts] = useState<DashboardCounts | null>(null);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [stats, setStats] = useState<StatsOverview | null>(null);
  const [severity, setSeverity] = useState("todos");
  const [error, setError] = useState("");
  const [loginOpen, setLoginOpen] = useState(false);
  const [legalDoc, setLegalDoc] = useState(currentLegalDoc());
  const [acceptedLegal, setAcceptedLegal] = useState(false);
  useEffect(() => {
    const onHash = () => setLegalDoc(currentLegalDoc());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [question, setQuestion] = useState("");
  const [entityId, setEntityId] = useState("");
  const [caseId, setCaseId] = useState("");
  const [answer, setAnswer] = useState("");
  const [asking, setAsking] = useState(false);
  const [explorerTerm, setExplorerTerm] = useState("");
  const [explorerRows, setExplorerRows] = useState<Record<string, unknown>[]>([]);
  const [obras, setObras] = useState<Record<string, unknown>[]>([]);
  const [obraUf, setObraUf] = useState("");

  const load = useCallback(async () => {
    if (!getToken()) return;
    try {
      const dash = await api<{ counts: DashboardCounts; recent_alerts: AlertItem[] }>("/dashboard/");
      setCounts(dash.counts);
      setAlerts(dash.recent_alerts ?? []);
      try { setStats(await api<StatsOverview>("/stats/overview/")); }
      catch { setStats(null); }
      try {
        const casos = await api<{ obras?: Record<string, unknown>[] }>("/casos-investigaveis/");
        setObras(casos.obras ?? []);
      } catch { setObras([]); }
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Falha ao carregar dados.");
    }
  }, []);

  useEffect(() => { void load(); }, [load, token]);

  const filteredAlerts = useMemo(
    () => alerts.filter((a) => severity === "todos" || a.severity === severity),
    [alerts, severity]
  );

  async function login(ev: React.FormEvent) {
    ev.preventDefault();
    if (!acceptedLegal) { setError("Marque a leitura dos Termos e da Política de Privacidade para entrar."); return; }
    try {
      const data = await api<{ token: string }>("/auth/token/", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      recordLegalAccept();
      setToken(data.token);
      void api("/auth/legal-accept/", { method: "POST", body: JSON.stringify({ version: LEGAL_VERSION }) }).catch(() => undefined);
      setTokenState(data.token);
      setLoginOpen(false);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Login falhou.");
    }
  }

  function logout() { setToken(null); setTokenState(null); setCounts(null); setAlerts([]); setStats(null); }

  async function ask() {
    setAsking(true); setAnswer("");
    try {
      const body: Record<string, string> = { question };
      if (entityId.trim()) body.entity_id = entityId.trim();
      if (caseId.trim()) body.case_id = caseId.trim();
      const data = await api<{ answer?: string; response?: string }>("/ai/assistant/", {
        method: "POST", body: JSON.stringify(body),
      });
      setAnswer(data.answer ?? data.response ?? JSON.stringify(data, null, 2));
    } catch (e) {
      setAnswer(
        e instanceof ApiError && e.status === 503
          ? "Assistente indisponível: o Ollama só responde no ambiente local (iniciar-nexo-local.ps1). No hospedado, ele não alcança seu notebook."
          : e instanceof Error ? e.message : "Falha ao perguntar."
      );
    } finally { setAsking(false); }
  }

  async function explore(term: string) {
    setExplorerTerm(term);
    if (!getToken()) return;
    try {
      const data = await api<{ results?: Record<string, unknown>[] } | Record<string, unknown>[]>(
        `/entities/?search=${encodeURIComponent(term)}`
      );
      setExplorerRows(Array.isArray(data) ? data : data.results ?? []);
    } catch { setExplorerRows([]); }
  }

  const metrics = counts ? [
    { label: "Fontes ativas", value: `${counts.active_sources}/${counts.sources}`, icon: Database },
    { label: "Evidências preservadas", value: counts.evidence, icon: ShieldCheck },
    { label: "Entidades", value: counts.entities, icon: Users },
    { label: "Alertas p/ revisão", value: counts.alerts_pending_review, icon: AlertTriangle },
    { label: "Casos abertos", value: counts.open_cases, icon: FileSearch },
    { label: "Cargos públicos", value: counts.public_roles, icon: Landmark },
  ] : [];

  if (legalDoc) return (<><LegalPage doc={legalDoc} /><CookieBanner /></>);

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 border-b bg-background/80 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-violet-600 font-bold text-white">N</div>
            <div>
              <p className="font-bold leading-none">NEXO</p>
              <p className="text-[11px] uppercase tracking-widest text-muted-foreground">Inteligência investigativa</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <Badge variant="outline" className="hidden sm:inline-flex">API: {API_BASE}</Badge>
            {token ? (
              <Button variant="outline" onClick={logout}><LogOut /> Sair</Button>
            ) : (
              <Dialog open={loginOpen} onOpenChange={setLoginOpen}>
                <DialogTrigger asChild><Button><LogIn /> Entrar</Button></DialogTrigger>
                <DialogContent>
                  <DialogHeader>
                    <DialogTitle>Entrar no NEXO</DialogTitle>
                    <DialogDescription>Use a conta criada pelo administrador. Os dados reais ficam atrás do login.</DialogDescription>
                  </DialogHeader>
                  <form onSubmit={login} className="space-y-3">
                    <Input placeholder="Usuário" value={username} onChange={(e) => setUsername(e.target.value)} required autoComplete="username" />
                    <Input placeholder="Senha" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />
                    <label className="flex items-start gap-2 text-sm">
                      <input type="checkbox" checked={acceptedLegal} onChange={(e) => setAcceptedLegal(e.target.checked)} className="mt-1" />
                      <span>Li e estou ciente dos <a className="underline" href="#/termos">Termos de Uso</a> e da <a className="underline" href="#/privacidade">Política de Privacidade</a> (rascunhos em revisão).</span>
                    </label>
                    {error && <p className="text-sm text-destructive">{error}</p>}
                    <Button type="submit" className="w-full">Entrar para ver os dados reais</Button>
                  </form>
                </DialogContent>
              </Dialog>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-10 px-4 py-10">
        <section className="overflow-hidden rounded-3xl border bg-gradient-to-br from-blue-600/20 via-violet-600/10 to-teal-500/10 p-8 sm:p-12">
          <Badge className="mb-4"><Sparkles className="mr-1 h-3 w-3" /> Fontes oficiais · evidência com hash</Badge>
          <h1 className="max-w-3xl text-4xl font-bold tracking-tight sm:text-5xl">
            Investigue o poder público com evidências verificáveis
          </h1>
          <p className="mt-4 max-w-2xl text-muted-foreground">
            Alerta é sinal para revisar, não é prova de corrupção. Correlação não é culpa:
            vale a presunção de inocência, e toda conclusão precisa de fonte, data e evidência.
          </p>
          {!token && (
            <Button size="lg" className="mt-6" onClick={() => setLoginOpen(true)}>
              <LogIn /> Entrar para ver os dados reais
            </Button>
          )}
        </section>

        {error && token && <p className="rounded-lg border border-destructive/50 bg-destructive/10 p-4 text-sm">{error}</p>}

        <section aria-label="Indicadores" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {token && metrics.length ? metrics.map((m) => (
            <Card key={m.label}>
              <CardHeader className="flex-row items-center justify-between space-y-0 pb-2">
                <CardDescription>{m.label}</CardDescription>
                <m.icon className="h-5 w-5 text-primary" />
              </CardHeader>
              <CardContent>
                <p className="text-4xl font-bold tabular-nums">
                  {typeof m.value === "number" ? m.value.toLocaleString("pt-BR") : m.value}
                </p>
              </CardContent>
            </Card>
          )) : (
            <Card className="sm:col-span-2 lg:col-span-3">
              <CardContent className="flex items-center gap-3 p-6 text-muted-foreground">
                <LayoutDashboard className="h-5 w-5" />
                Entre para carregar métricas, alertas, gráficos e evidências reais da base coletada.
              </CardContent>
            </Card>
          )}
        </section>

        <section className="space-y-4">
          <h2 className="flex items-center gap-2 text-2xl font-bold"><Landmark /> Módulos por Poder e esfera</h2>
          <p className="text-sm text-muted-foreground">
            Cada módulo filtra a base já coletada. Módulo vazio significa fonte ainda não coletada — não ausência de pessoas.
          </p>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {MODULES.map((m) => (
              <Card key={m.name} className="transition hover:border-primary/60">
                <CardHeader>
                  <m.icon className="mb-2 h-6 w-6 text-primary" />
                  <CardTitle className="text-base">{m.name}</CardTitle>
                  <CardDescription>{m.desc}</CardDescription>
                </CardHeader>
                <CardContent>
                  <Button variant="secondary" size="sm" onClick={() => void explore(m.term)}>
                    <Search /> Explorar “{m.term}”
                  </Button>
                </CardContent>
              </Card>
            ))}
          </div>
          {explorerTerm && (
            <Card>
              <CardHeader><CardTitle className="text-base">Entidades para “{explorerTerm}”</CardTitle></CardHeader>
              <CardContent>
                {!token ? <p className="text-sm text-muted-foreground">Entre para consultar a base.</p>
                : !explorerRows.length ? <p className="text-sm text-muted-foreground">Nenhuma entidade coletada com esse termo ainda.</p>
                : <ul className="space-y-2 text-sm">{explorerRows.slice(0, 20).map((r, i) => (
                    <li key={String(r.id ?? i)} className="flex justify-between border-b border-border/50 pb-2">
                      <span>{String(r.name ?? "—")}</span>
                      <Badge variant="outline">{String(r.entity_type ?? "")}</Badge>
                    </li>))}</ul>}
              </CardContent>
            </Card>
          )}
        </section>

        <section className="space-y-4">
          <h2 className="flex items-center gap-2 text-2xl font-bold"><AlertTriangle /> Alertas recentes</h2>
          <div className="flex flex-wrap gap-2">
            {["todos", "high", "medium", "low"].map((s) => (
              <Button key={s} size="sm" variant={severity === s ? "default" : "outline"} onClick={() => setSeverity(s)}>
                {s === "todos" ? "Todos" : s === "high" ? "Prioridade alta" : s === "medium" ? "Média" : "Baixa"}
              </Button>
            ))}
          </div>
          {!token ? <p className="text-muted-foreground">Entre para ver os alertas.</p>
          : !filteredAlerts.length ? <p className="text-muted-foreground">Nenhum alerta nesta categoria — pode significar que as análises ainda não rodaram sobre os dados coletados.</p>
          : <div className="grid gap-4 lg:grid-cols-2">{filteredAlerts.map((a) => (
              <Card key={a.id}>
                <CardHeader>
                  <div className="flex items-start justify-between gap-3">
                    <CardTitle className="text-base">{a.title}</CardTitle>
                    <Badge variant={a.severity === "high" ? "destructive" : "secondary"}>{a.severity}</Badge>
                  </div>
                  <CardDescription>{new Date(a.created_at).toLocaleString("pt-BR")} · {a.status}</CardDescription>
                </CardHeader>
                <CardContent><p className="text-sm text-muted-foreground">{a.summary}</p></CardContent>
              </Card>))}</div>}
        </section>


        <section className="space-y-4">
          <h2 className="flex items-center gap-2 text-2xl font-bold"><FileSearch /> Obras e casos investigáveis</h2>
          <p className="text-sm text-muted-foreground">
            Sinais automatizados de obras paradas, atrasos, aditivos e descompasso pago x avanço físico,
            a partir de fontes oficiais. Sinal não é prova de crime: é fila de revisão humana com dossiê exportável.
          </p>
          <Input placeholder="Filtrar por UF (ex.: RJ)" value={obraUf} maxLength={2}
            onChange={(e) => setObraUf(e.target.value.toUpperCase())} className="max-w-xs" />
          {!token ? <p className="text-muted-foreground">Entre para ver as obras.</p>
          : !obras.filter((o) => !obraUf || o.uf === obraUf).length
            ? <p className="text-muted-foreground">Nenhuma obra com sinal ainda. Rode coletar_obras_pncp e analisar_obras.</p>
            : <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {obras.filter((o) => !obraUf || o.uf === obraUf).map((o) => (
                  <Card key={String(o.id)}>
                    <CardHeader>
                      <div className="flex items-start justify-between gap-3">
                        <CardTitle className="text-base">{String(o.title ?? "Obra")}</CardTitle>
                        <Badge variant="destructive">{String(o.max_score ?? 0)} pts</Badge>
                      </div>
                      <CardDescription>{String(o.municipality ?? "")}/{String(o.uf ?? "")} · {String(o.status ?? "")}</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-1 text-sm text-muted-foreground">
                      <p>{String(o.company ?? "")}</p>
                      <p>Contratado: R$ {String(o.contracted_value ?? "-")} · Pago: R$ {String(o.paid_value ?? "-")}</p>
                      <p>{String(o.signal_count ?? 0)} sinais para revisão</p>
                      {typeof o.source_url === "string" && o.source_url && (
                        <a className="underline" href={o.source_url} target="_blank" rel="noopener noreferrer">Fonte oficial</a>)}
                    </CardContent>
                  </Card>))}
              </div>}
        </section>

        <section className="space-y-4">
          <h2 className="flex items-center gap-2 text-2xl font-bold"><BarChart3 /> Gráficos — onde estão os casos interessantes</h2>
          <div className="grid gap-4 lg:grid-cols-2">
            <BarChart title="Alertas por prioridade" data={stats?.alerts_by_severity} empty="Entre e rode as análises para ver a distribuição por prioridade." />
            <BarChart title="Alertas por fonte" data={stats?.alerts_by_source} empty="Sem alertas atribuídos a fontes ainda." />
            <BarChart title="Alertas por cidade" data={stats?.alerts_by_city} empty="Cidade só aparece quando a entidade do alerta tem município coletado." />
            <BarChart title="Alertas por partido" data={stats?.alerts_by_party} empty="Partido só aparece quando há cargo com partido coletado." />
            <BarChart title="Casos por cidade" data={stats?.cases_by_city} empty="Nenhum caso com cidade atribuída ainda." />
            <BarChart title="Casos por partido" data={stats?.cases_by_party} empty="Nenhum caso com partido atribuído ainda." />
          </div>
        </section>

        <section className="space-y-4">
          <h2 className="flex items-center gap-2 text-2xl font-bold"><Wallet /> Gastos por partido — quanto subiu</h2>
          <div className="grid gap-4 lg:grid-cols-2">
            <MoneyTable title="Gastos de eleição (TSE)" rows={stats?.election_spending_by_party_year}
              empty="Estrutura pronta: aparece quando a prestação de contas do TSE for importada. Nenhum valor é estimado." />
            <MoneyTable title="Gastos públicos (cota parlamentar)" rows={stats?.public_spending_by_party_year}
              empty="Estrutura pronta: aparece quando a cota da Câmara for coletada. Nenhum valor é estimado." />
          </div>
        </section>

        <section className="space-y-4">
          <h2 className="flex items-center gap-2 text-2xl font-bold"><Scale /> O que está sendo aprovado na Câmara</h2>
          <p className="text-sm text-muted-foreground">
            Explicação em linguagem simples a partir do tipo, da ementa e da situação oficiais — sem opinião.
          </p>
          {!stats?.camara_propositions?.length ? (
            <Card><CardContent className="p-6 text-sm text-muted-foreground">
              Nenhuma proposição coletada ainda. Rode a coleta da Câmara com proposições para preencher esta seção.
            </CardContent></Card>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {stats.camara_propositions.slice(0, 10).map((p, i) => (
                <Card key={i}>
                  <CardHeader>
                    <CardTitle className="text-base">{p.title}</CardTitle>
                    <CardDescription>{[p.type, p.status, p.author].filter(Boolean).join(" · ")}</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2 text-sm text-muted-foreground">
                    {p.explanation && <p><strong className="text-foreground">O que é:</strong> {p.explanation}</p>}
                    {p.what_changes && <p><strong className="text-foreground">O que muda se aprovar:</strong> {p.what_changes}</p>}
                    {p.who_is_affected && <p><strong className="text-foreground">Quem pode ser afetado:</strong> {p.who_is_affected}</p>}
                    {p.next_step && <p><strong className="text-foreground">Próximo passo:</strong> {p.next_step}</p>}
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-4">
          <h2 className="flex items-center gap-2 text-2xl font-bold"><Bot /> Assistente investigativo (Ollama local)</h2>
          <Card>
            <CardHeader>
              <CardDescription>
                Funciona no ambiente local com Ollama ligado; no hospedado responde indisponível.
                As respostas citam evidências e não são prova.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <Input placeholder="Pergunte sobre uma entidade ou caso..." value={question}
                onChange={(e) => setQuestion(e.target.value)} />
              <div className="grid gap-3 sm:grid-cols-2">
                <Input placeholder="ID da entidade (opcional)" value={entityId} onChange={(e) => setEntityId(e.target.value)} />
                <Input placeholder="ID do caso (opcional)" value={caseId} onChange={(e) => setCaseId(e.target.value)} />
              </div>
              <Button onClick={() => void ask()} disabled={asking || !question.trim() || !token}>
                <Bot /> {asking ? "Pensando..." : "Perguntar"}
              </Button>
              {!token && <p className="text-sm text-muted-foreground">Entre para usar o assistente.</p>}
              {answer && <div className="whitespace-pre-wrap rounded-lg bg-secondary/60 p-4 text-sm">{answer}</div>}
            </CardContent>
          </Card>
        </section>

        <footer className="border-t pt-6 text-sm text-muted-foreground">
          <p>NEXO · Inteligência Investigativa — construído para evidências, transparência e revisão humana.</p>
          <div className="mt-3"><LegalLinks /></div>
        </footer>
        <CookieBanner />
      </main>
    </div>
  );
}
