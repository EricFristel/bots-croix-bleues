# Lit des pages scannees d un PDF avec la reconnaissance de texte integree a Windows.
param([string]$Pdf,[int]$Debut,[int]$Fin)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$m=[WindowsRuntimeSystemExtensions].GetMethods()
$op=$m|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'}|select -First 1
$ac=$m|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction'}|select -First 1
function Wait-Op($o,$t){$k=$op.MakeGenericMethod($t).Invoke($null,@($o));$k.Wait();$k.Result}
$f=Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Pdf)) ([Windows.Storage.StorageFile])
$d=Wait-Op ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($f)) ([Windows.Data.Pdf.PdfDocument])
$l=[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]::new('fr-FR')
$e=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($l)
foreach($n in $Debut..[Math]::Min($Fin,$d.PageCount)){
$p=$d.GetPage($n-1)
$s=New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
$o=New-Object Windows.Data.Pdf.PdfPageRenderOptions
$o.DestinationWidth=1800
$ac.Invoke($null,@($p.RenderToStreamAsync($s,$o))).Wait()
# L image de la page est gardee a cote du PDF, pour joindre les plans aux alertes.
$r=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($s.GetInputStreamAt(0))
$g=[IO.File]::Create((Join-Path (Split-Path $Pdf) "$n.png"));$r.CopyTo($g);$g.Close()
"`f"
$b=Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
$i=Wait-Op ($b.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
(Wait-Op ($e.RecognizeAsync($i)) ([Windows.Media.Ocr.OcrResult])).Lines|%{$_.Text}
}
