param([string]$src, [string]$dst, [string]$pdf)
$ErrorActionPreference = "Stop"
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {
  $d = $w.Documents.Open($src, $false, $false)
  $d.Fields.Update() | Out-Null
  foreach ($toc in $d.TablesOfContents) {
    $toc.Update()
    foreach ($p in $toc.Range.Paragraphs) { foreach ($t in $p.TabStops) { $t.Leader = 0 } }
  }
  $d.Repaginate()
  foreach ($toc in $d.TablesOfContents) { $toc.UpdatePageNumbers() }
  foreach ($toc in $d.TablesOfContents) { foreach ($p in $toc.Range.Paragraphs) { foreach ($t in $p.TabStops) { $t.Leader = 0 } } }
  foreach ($toc in $d.TablesOfContents) { $toc.Range.Font.AllCaps = $false; $toc.Range.Font.Bold = $false }
  $d.SaveAs2($dst, 16)
  $d.ExportAsFixedFormat($pdf, 17)
  "pages: " + $d.ComputeStatistics(2)
  $d.Close($false)
} finally { $w.Quit() }
