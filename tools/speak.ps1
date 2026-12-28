# Reads a text file aloud into a WAV with Windows' own voices (worker/speech.py runs this).
#   powershell -File tools\speak.ps1 -List
#   powershell -File tools\speak.ps1 -Language he -TextFile in.txt -Out out.wav
param([string]$Language = 'he', [string]$Voice = '', [string]$TextFile, [string]$Out, [switch]$List)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

function Fail([string]$why) { [Console]::Error.WriteLine($why); exit 1 }

try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
    $all = @([Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices)
    if ($List) {
        $all | ForEach-Object { "$($_.Language)  $($_.DisplayName)" }
        exit 0
    }
    $fits = @($all | Where-Object { $_.Language -like "$Language*" -and $_.DisplayName -like "*$Voice*" })
    if (-not $fits) {
        $name = if ($Language -eq 'he') { 'Hebrew' } else { $Language }
        Fail "Windows has no $name voice$(if ($Voice) { " called $Voice" }): add it in Settings > Time & language > Speech > Add voices"
    }
    $synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
    $synth.Voice = $fits[0]
    $text = [IO.File]::ReadAllText($TextFile, [Text.Encoding]::UTF8)

    # PowerShell can't await: turn the Windows operation into a .NET task and wait for it.
    $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
    $task = $asTask.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke(
        $null, @($synth.SynthesizeTextToStreamAsync($text)))
    if (-not $task.Wait(35000)) { Fail 'the Windows voice took too long' }

    $in = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($task.Result)
    $file = [IO.File]::Create($Out)
    try { $in.CopyTo($file) } finally { $file.Close(); $in.Close() }
} catch {
    Fail "the Windows voice failed: $($_.Exception.Message)"
}
