# An outside source following PLUGINS.md, Source Contract: Any Program.
# By default read calendar.json beside this script. config.export overrides it.
# Resolve a relative config.export against the person's home from the request.
# Run with powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File <script>.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)

try {
    $request = [Console]::In.ReadToEnd() | ConvertFrom-Json
    if ($request.schema -ne 1 -or $request.kind -ne 'source') {
        throw 'Expected schema 1 and kind source.'
    }
    if ($null -eq $request.since -or $request.since -is [string] -or $request.since -is [bool]) {
        throw 'Expected a numeric since timestamp.'
    }
    $since = [double]$request.since
    $export = Join-Path $PSScriptRoot 'calendar.json'
    $need = 'Export the calendar to calendar.json beside this script first.'
    if ($request.config.PSObject.Properties['export']) {
        $export = [string]$request.config.export
        $need = 'Export the calendar to config.export first.'
        if (-not $export.Trim()) { throw 'config.export must name a file.' }
        if (-not [System.IO.Path]::IsPathRooted($export)) {
            $export = Join-Path $request.home $export
        }
    }
    if (-not (Test-Path -LiteralPath $export)) {
        [Console]::Out.WriteLine((@{
            schema = 1; ok = $false; need = $need
        } | ConvertTo-Json -Compress))
        exit 1
    }

    $raw = [System.IO.File]::ReadAllText($export, [System.Text.Encoding]::UTF8)
    if (-not $raw.TrimStart().StartsWith('[')) { throw 'Expected a JSON list of events.' }
    $events = ConvertFrom-Json -InputObject $raw
    $lines = @()
    $mark = $since
    foreach ($event in $events) {
        $changed = [double]$event.changed
        $start = [double]$event.start
        if ($changed -le $since) { continue }
        $when = [DateTimeOffset]::FromUnixTimeSeconds([long]$start).UtcDateTime.ToString("yyyy-MM-dd HH:mm 'UTC'")
        # Keep one line per event. The caller masks the returned text.
        $title = ([string]$event.title) -replace '\s+', ' '
        $with = ([string]$event.with) -replace '\s+', ' '
        $lines += "$when | $title | with $with"
        $mark = [Math]::Max($mark, $changed)
    }
    [Console]::Out.WriteLine((@{
        schema = 1; ok = $true; text = ($lines -join "`n"); mark = $mark
    } | ConvertTo-Json -Compress))
    exit 0
} catch {
    [Console]::Error.WriteLine('Calendar source is broken: ' + $_.Exception.Message)
    exit 2
}
