# Make the winter theme's Santa lines (sounds/winter/*.wav) with Windows text-to-speech, deepened & warmed with ffmpeg.
# pwsh tools/make_santa.ps1 -Out sounds/winter -Tmp <scratch folder>
param([string]$Out, [string]$Tmp, [double]$Target = -5)
Add-Type -AssemblyName System.Speech
function Ho($p) { "<prosody pitch=`"$p`">ho,</prosody>" }
$laugh = '<prosody rate="-40%">' + '<prosody pitch="+15%">Ho,</prosody> ' + (Ho '+5%') + ' ' + (Ho '-5%') + '</prosody>'
$lines = [ordered]@{
  "hohoho"  = $laugh
  "merry"   = $laugh + '<break time="200ms"/><prosody rate="-25%" pitch="+5%">Merry Christmas, everyone.</prosody>'
  "dasher"  = '<prosody rate="-20%">Now, Dasher. Now, Dancer. Now, Prancer and Vixen.</prosody>'
  "rudolph" = '<prosody rate="-25%">On, Rudolph. <break time="150ms"/> Lead the way, my friend.</prosody>'
}
# deeper & bigger (pitch down, tempo kept), warm low-mids, softer highs, a big room, squeezed loud
$af = "asetrate=22050*0.82,aresample=22050,atempo=1.22," +
      "equalizer=f=220:t=q:w=1:g=6,equalizer=f=3500:t=q:w=1:g=-4,highpass=f=90," +
      "aecho=0.8:0.7:60|120:0.3|0.18," +
      "acompressor=threshold=-24dB:ratio=10:attack=3:release=100:makeup=10," +
      "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,apad=pad_dur=0.15"
foreach ($k in $lines.Keys) {
  $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
  $s.SelectVoice("Microsoft David Desktop")
  $raw = Join-Path $Tmp "$k-raw.wav"; $mid = Join-Path $Tmp "$k-mid.wav"
  $s.SetOutputToWaveFile($raw)
  $s.SpeakSsml('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">' + $lines[$k] + '</speak>')
  $s.Dispose()
  ffmpeg -y -loglevel error -i $raw -af $af -ac 1 -ar 22050 $mid
  $i = [double]([regex]::Matches((ffmpeg -hide_banner -i $mid -af ebur128 -f null - 2>&1 | Out-String), 'I:\s+(-?[\d.]+) LUFS') | Select-Object -Last 1).Groups[1].Value
  $gain = $Target - $i
  ffmpeg -y -loglevel error -i $mid -af "volume=${gain}dB,alimiter=limit=0.89:level=false" -ac 1 -ar 22050 -sample_fmt s16 (Join-Path $Out "$k.wav")
  Remove-Item $raw, $mid
}
Get-ChildItem $Out -Filter *.wav | % {
  $l = [regex]::Matches((ffmpeg -hide_banner -i $_.FullName -af ebur128 -f null - 2>&1 | Out-String), 'I:\s+(-?[\d.]+) LUFS') | Select-Object -Last 1
  "{0} {1:N0} KB {2} LUFS" -f $_.Name, ($_.Length/1KB), $l.Groups[1].Value }
