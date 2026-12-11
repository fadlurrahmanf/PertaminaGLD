$ErrorActionPreference='Stop'
$base='http://127.0.0.1:5174'
$health=Invoke-RestMethod "$base/api/health"
$headers=@{'X-GLD-Bridge-Token'=$health.csrfToken}
$recent=Invoke-RestMethod "$base/api/serial/recent?slot=1" -Headers $headers
$seq=$recent.sequence
$log='outputs\gld4-i2c-investigation-20261208\gld4-mq5-mq2-curve-20261210.log'
"Started $(Get-Date -Format o)" | Set-Content $log
$body=@{slot=1;line='RUN_FULLSCALE_SWEEP_JSON {"channel":3,"curve":true}'}|ConvertTo-Json -Compress
Invoke-RestMethod "$base/api/serial/write" -Method Post -Headers $headers -ContentType 'application/json' -Body $body | Out-Null
$deadline=(Get-Date).AddMinutes(14)
$count=0;$done=$false;$ack=$false
while((Get-Date) -lt $deadline -and -not $done) {
 Start-Sleep -Milliseconds 500
 $r=Invoke-RestMethod "$base/api/serial/recent?slot=1&after=$seq" -Headers $headers -TimeoutSec 8
 foreach($entry in $r.lines){
  $seq=[Math]::Max($seq,[long]$entry.sequence)
  $line=[string]$entry.line
  if($line -match 'GLD4_CURVE_|RUN_FULLSCALE_SWEEP') {
   Add-Content -LiteralPath $log -Value $line
   if($line -match 'fixed-gain curve started'){$ack=$true;Write-Output 'Sweep accepted'}
   if($line -match 'GLD4_CURVE_SET'){$count++;if($count % 25 -eq 0){Write-Output "PROGRESS $count/306"}}
   if($line -match 'GLD4_CURVE_RESULT'){Write-Output $line;$done=$true}
   if($line -match 'RUN_FULLSCALE_SWEEP.*rejected'){Write-Output $line;$done=$true}
  }
 }
}
if(-not $done){Write-Output "NO_RESULT points=$count accepted=$ack log=$log"}
