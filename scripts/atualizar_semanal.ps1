# Atualização semanal feita no PC (no Brasil), para renovar as fontes que bloqueiam o GitHub (CONFAZ e Planalto).
# Agendada no Agendador de Tarefas do Windows ("Consulta tributaria - atualizacao semanal").
# Só publica se a conferência automática passar. Em caso de erro, nada é publicado e abre uma issue no GitHub.
$ErrorActionPreference = 'Continue'
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz
$log = Join-Path $raiz 'atualizacao.log'
function Escrever($t) { [IO.File]::AppendAllText($log, "$(Get-Date -Format 'yyyy-MM-dd HH:mm') $t`r`n") }
function Rodar($cmd) { cmd /c "$cmd >> `"$log`" 2>&1"; return $LASTEXITCODE }

try {
    Escrever 'Início'
    if ((Rodar 'git pull -q --rebase') -ne 0) { throw 'git pull falhou' }
    $anterior = Join-Path $env:TEMP 'consulta-anterior.json'
    cmd /c "git show HEAD:docs/dados.json > `"$anterior`""
    if ((Rodar 'python -X utf8 scripts/montar_base.py --baixar') -ne 0) { throw 'montar_base.py falhou' }
    if ((Rodar 'python -X utf8 scripts/conferir_base.py') -ne 0) { throw 'conferência falhou: nada foi publicado' }
    $codigo = Rodar "python -X utf8 scripts/registrar_mudancas.py `"$anterior`""
    if ($codigo -ne 0 -and $codigo -ne 3) { throw 'registrar_mudancas.py falhou' }

    git add docs/dados.json fontes-guardadas
    git diff --cached --quiet
    if ($LASTEXITCODE -ne 0) {
        $msg = "Atualiza tabelas pelo PC em $(Get-Date -Format 'yyyy-MM-dd')"
        if ($codigo -eq 0 -and (Test-Path mudancas.md)) { $msg += "`n`n" + (Get-Content mudancas.md -Raw -Encoding UTF8) }
        git commit -q -m $msg
        if ((Rodar 'git push -q') -ne 0) { throw 'git push falhou' }
        Escrever 'Publicado'
    } else {
        Escrever 'Sem mudanças'
    }
} catch {
    Escrever "ERRO: $_"
    git checkout -- docs/dados.json
    gh issue create --title "Atualização semanal no PC falhou em $(Get-Date -Format 'dd/MM/yyyy')" --body "Erro: $_`n`nNada foi publicado. Veja o arquivo atualizacao.log na pasta do projeto, no PC."
    exit 1
}
