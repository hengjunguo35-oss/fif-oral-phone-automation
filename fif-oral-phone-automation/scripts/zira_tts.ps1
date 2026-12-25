param(
    [Parameter(Mandatory = $true)][string]$TextJson,
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$Prefix = "clip",
    [string]$Voice = "Microsoft Zira Desktop",
    [int]$Rate = 0,
    [int]$Volume = 100
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech

$parsed = Get-Content -LiteralPath $TextJson -Raw -Encoding UTF8 | ConvertFrom-Json
# Windows PowerShell 5's ConvertFrom-Json returns an Object[] as one pipeline
# object, so wrapping the pipeline itself in @() would nest the array.  Expand
# the variable instead.
$texts = @($parsed)
if ($texts.Count -eq 0) { throw "TextJson must contain a non-empty JSON string array." }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
    16000,
    [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
    [System.Speech.AudioFormat.AudioChannel]::Mono
)

for ($i = 0; $i -lt $texts.Count; $i++) {
    $path = Join-Path $OutDir ("{0}_{1:d2}.wav" -f $Prefix, ($i + 1))
    $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
    try {
        $speaker.SelectVoice($Voice)
        $speaker.Rate = $Rate
        $speaker.Volume = $Volume
        $speaker.SetOutputToWaveFile($path, $format)
        $speaker.Speak([string]$texts[$i])
        $speaker.SetOutputToNull()
    }
    finally {
        $speaker.Dispose()
    }
    Write-Output ("{0}`t{1}" -f $path, $texts[$i])
}
