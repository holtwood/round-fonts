# SPDX-License-Identifier: MIT
# Run with PowerShell 7 on Windows against a folder with the four TTC files.
param([Parameter(Mandatory)][string]$FontDirectory)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationCore
$directory = (Resolve-Path -LiteralPath $FontDirectory).ProviderPath
$families = [Windows.Media.Fonts]::GetFontFamilies([uri]($directory.TrimEnd('\') + '\'))
$en = [Windows.Markup.XmlLanguage]::GetLanguage('en-US')
$zh = [Globalization.CultureInfo]::GetCultureInfo('zh-CN')
$expected = @{
    'Ink Round' = '墨圆体'
    'Clear Round' = '清圆体'
    'Ink Round NF' = '墨圆体 NF'
    'Clear Round NF' = '清圆体 NF'
}

foreach ($name in $expected.Keys) {
    $family = $families | Where-Object { $_.FamilyNames[$en] -eq $name }
    if (!$family) { throw "缺少 $name" }
    $styles = @()
    foreach ($type in $family.GetTypefaces()) {
        $face = $null
        if (!$type.TryGetGlyphTypeface([ref]$face)) { throw "无法读取 $name 字型" }
        if ($face.StyleSimulations -ne 'None') { continue }
        $file = $name.Replace(' ', '') + '.ttc'
        if ([IO.Path]::GetFileName($face.FontUri.LocalPath) -ne $file) { throw "请将 $file 放在独立的 TTC 目录" }
        if ($face.FamilyNames[$zh] -ne $expected[$name]) { throw "$name 中文名称不匹配" }
        $style = "$($type.Style) $($type.Weight)"
        foreach ($char in '量墨清O0☑⚙ₙ✧'.ToCharArray()) {
            $glyph = $face.CharacterToGlyphMap[[int]$char]
            if (!$glyph -or $face.GetGlyphOutline($glyph, 16, 16).IsEmpty()) {
                throw "$name $style 字形缺失或为空 $char"
            }
        }
        foreach ($cp in 0xE0B0, 0xF09B, 0xF0320) {
            $hasIcon = $face.CharacterToGlyphMap.ContainsKey($cp)
            if ($hasIcon -ne $name.EndsWith(' NF')) { throw "$name 图标覆盖异常 $cp" }
            if ($hasIcon -and $face.GetGlyphOutline($face.CharacterToGlyphMap[$cp], 16, 16).IsEmpty()) {
                throw "$name 图标为空 $cp"
            }
        }
        $styles += $style
    }
    $required = 'Normal Normal', 'Normal Bold', 'Italic Normal', 'Italic Bold'
    if (Compare-Object $required $styles) { throw "$name 字型不匹配 $styles" }
    Write-Output "通过 $name / $($expected[$name])，四个实体字型"
}
