import { useEffect, useState } from "react";
import { LEGAL_VERSION, getCookiePrefs, setCookiePrefs } from "@/lib/consent";
import { Button } from "@/components/ui/button";

export const LEGAL_ROUTES = { "#/privacidade": "privacidade", "#/cookies": "cookies", "#/termos": "termos" } as const;
type Doc = (typeof LEGAL_ROUTES)[keyof typeof LEGAL_ROUTES];

const PENDENTE = "[A PREENCHER PELO RESPONSÁVEL: razão social, CNPJ, endereço e e-mail do encarregado (DPO)]";

const Aviso = () => (
  <p className="rounded-lg border border-yellow-500/50 bg-yellow-500/10 p-3 text-sm">
    <strong>RASCUNHO — precisa de revisão de advogado antes de valer.</strong> Versão {LEGAL_VERSION}. Este texto
    descreve o que o sistema faz hoje, mas não foi validado juridicamente; bases legais e prazos abaixo são
    propostas a confirmar.
  </p>
);

const DOCS: Record<Doc, { title: string; body: JSX.Element }> = {
  privacidade: {
    title: "Política de Privacidade (LGPD)",
    body: (
      <>
        <h2>1. Quem é o controlador</h2>
        <p>{PENDENTE}</p>
        <h2>2. Quais dados o NEXO trata</h2>
        <ul>
          <li><strong>Conta de acesso</strong> (criada por um administrador; não há cadastro aberto): nome de usuário, senha (armazenada apenas como hash) e indicadores de perfil (administrador ou não).</li>
          <li><strong>Sessão</strong>: um token de acesso com validade limitada, guardado no <code>sessionStorage</code> do navegador (apagado ao fechar a aba ou ao sair).</li>
          <li><strong>Trabalho dentro do sistema</strong>: autoria de casos, notas, eventos e revisões de alertas, vinculados ao usuário que os criou.</li>
          <li><strong>Registro de ciência</strong>: ao entrar, a versão dos Termos/Política que você declarou ter lido e a data, vinculadas à sua conta (sem IP ou dados do dispositivo).</li>
          <li><strong>Perguntas ao assistente</strong>: o texto enviado é processado pelo serviço de IA configurado pelo operador; o sistema não grava as perguntas em tabela própria (a confirmar pelo operador conforme o serviço usado).</li>
          <li><strong>Registros técnicos de acesso</strong> (por exemplo, endereço IP) podem ser gerados pela infraestrutura de hospedagem; o aplicativo NEXO não os grava em seu banco. A confirmar com o provedor.</li>
          <li><strong>Dados de fontes públicas oficiais</strong> (contratos, sanções, cargos públicos etc.) sobre pessoas e empresas, tratados para análise de interesse público, com a fonte e o hash da evidência registrados.</li>
        </ul>
        <h2>3. Finalidades e bases legais (propostas)</h2>
        <p>Operar o acesso restrito e a segurança do sistema (execução de contrato/legítimo interesse); análise de dados públicos para controle social e transparência (base a definir por advogado, considerando o art. 7º, §§ 3º e 4º, da LGPD). Não há venda de dados nem publicidade.</p>
        <h2>4. Compartilhamento</h2>
        <p>Provedores de infraestrutura (hospedagem) como operadores. Não há analytics, pixel de rede social, fontes ou scripts de terceiros no site. Lista de operadores a confirmar pelo responsável.</p>
        <h2>5. Retenção</h2>
        <p>O token expira (padrão de 12 horas). Demais prazos: a definir pelo responsável.</p>
        <h2>6. Seus direitos (art. 18 da LGPD)</h2>
        <p>Confirmação de tratamento, acesso, correção, anonimização/bloqueio/eliminação quando cabível, portabilidade, informação sobre compartilhamento e revogação de consentimento. Para exercer: {PENDENTE}.</p>
        <h2>7. Aviso sobre alertas</h2>
        <p>Alertas são sinais para revisão humana, não prova de irregularidade; ver os Termos de Uso.</p>
      </>
    ),
  },
  cookies: {
    title: "Política de Cookies e armazenamento local",
    body: (
      <>
        <h2>O que é usado hoje</h2>
        <ul>
          <li><strong>Essencial — token de sessão</strong> (<code>sessionStorage</code>, chave <code>nexo_token</code>): mantém você autenticado; some ao fechar a aba.</li>
          <li><strong>Essencial — sua escolha de cookies e o registro de leitura dos Termos</strong> (<code>localStorage</code>, chaves <code>nexo_cookie_prefs</code> e <code>nexo_legal_accept</code>): guardam sua decisão, data e versão do texto.</li>
          <li><strong>Cookies do servidor</strong> (sessão/CSRF do Django, usados na área administrativa da API): essenciais, não servem para rastreamento.</li>
        </ul>
        <h2>Não essenciais</h2>
        <p>Nenhum é usado hoje (sem analytics, publicidade, pixel ou embeds). Se algum for adicionado no futuro, só será carregado depois do seu aceite, e esta política será atualizada.</p>
        <h2>Mudar sua escolha</h2>
        <p>Use o link “Preferências de cookies” no rodapé a qualquer momento.</p>
      </>
    ),
  },
  termos: {
    title: "Termos de Uso",
    body: (
      <>
        <h2>1. Acesso</h2>
        <p>O NEXO é de acesso restrito a contas criadas por administrador. Você é responsável pelo sigilo da sua senha e pelo uso da sua conta.</p>
        <h2>2. Alerta é sinal para revisão, não prova</h2>
        <p>Alertas, cruzamentos e resumos do NEXO são <strong>sinais para revisão humana</strong>. Não constituem prova, acusação ou conclusão sobre irregularidade. Correlação não é culpa; vale a presunção de inocência. Toda conclusão exige conferência das fontes, datas e evidências por pessoa responsável.</p>
        <h2>3. Limitações dos dados</h2>
        <p>Os dados vêm de fontes públicas oficiais, podem estar incompletos, defasados ou conter erros da origem; parte das fontes é amostra.</p>
        <h2>4. Uso adequado</h2>
        <p>Proibido usar o sistema para assédio, exposição indevida de pessoas ou divulgação de alertas como se fossem fatos comprovados.</p>
        <h2>5. Responsável e foro</h2>
        <p>{PENDENTE}. Cláusulas de responsabilidade, propriedade e foro: a definir com advogado.</p>
      </>
    ),
  },
};

export function currentLegalDoc(): Doc | null {
  return (LEGAL_ROUTES as Record<string, Doc>)[window.location.hash] ?? null;
}

export function LegalPage({ doc }: { doc: Doc }) {
  const d = DOCS[doc];
  return (
    <div className="mx-auto max-w-3xl space-y-4 px-4 py-10 [&_h2]:mt-6 [&_h2]:text-lg [&_h2]:font-semibold [&_li]:ml-5 [&_li]:list-disc [&_p]:mt-2 [&_ul]:mt-2">
      <a className="text-sm underline" href="#/" onClick={() => { window.location.hash = ""; }}>← Voltar ao NEXO</a>
      <h1 className="text-3xl font-bold">{d.title}</h1>
      <Aviso />
      {d.body}
      <LegalLinks />
    </div>
  );
}

export function LegalLinks({ onPrefs }: { onPrefs?: () => void }) {
  return (
    <nav className="flex flex-wrap gap-4 text-sm" aria-label="Documentos legais">
      <a className="underline" href="#/privacidade">Política de Privacidade</a>
      <a className="underline" href="#/cookies">Política de Cookies</a>
      <a className="underline" href="#/termos">Termos de Uso</a>
      <button type="button" className="underline" onClick={onPrefs ?? (() => window.dispatchEvent(new Event("nexo-cookie-prefs")))}>
        Preferências de cookies
      </button>
    </nav>
  );
}

export function CookieBanner() {
  const [open, setOpen] = useState(getCookiePrefs() === null);
  useEffect(() => {
    const show = () => setOpen(true);
    window.addEventListener("nexo-cookie-prefs", show);
    return () => window.removeEventListener("nexo-cookie-prefs", show);
  }, []);
  if (!open) return null;
  const choose = (v: boolean) => { setCookiePrefs(v); setOpen(false); };
  return (
    <div role="dialog" aria-label="Preferências de cookies" className="fixed inset-x-0 bottom-0 z-50 border-t bg-background p-4 shadow-lg">
      <div className="mx-auto flex max-w-4xl flex-col gap-3 sm:flex-row sm:items-center">
        <p className="flex-1 text-sm">
          Usamos apenas armazenamento essencial (sessão e sua escolha). Não usamos cookies de análise ou publicidade hoje;
          se isso mudar, só ativaremos com o seu aceite. <a className="underline" href="#/cookies">Saiba mais</a>.
        </p>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => choose(false)}>Recusar não essenciais</Button>
          <Button variant="outline" onClick={() => choose(true)}>Aceitar não essenciais</Button>
        </div>
      </div>
    </div>
  );
}
