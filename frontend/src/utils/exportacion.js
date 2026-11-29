const cellValue = (column, row) => {
  const value = typeof column.value === 'function'
    ? column.value(row)
    : typeof column.field === 'function' ? column.field(row) : row?.[column.field]
  return typeof column.format === 'function' ? column.format(value, row) : value
}

const csvCell = value => `"${String(value ?? '').replaceAll('"', '""')}"`

export function descargarCsv(nombre, columnas, filas, metadatos = []) {
  const contenido = []
  for (const linea of metadatos) contenido.push([csvCell(linea), ...columnas.slice(1).map(() => '""')].join(';'))
  contenido.push(columnas.map(col => csvCell(col.label)).join(';'))
  for (const fila of filas) contenido.push(columnas.map(col => csvCell(cellValue(col, fila))).join(';'))
  descargarBlob(nombre.endsWith('.csv') ? nombre : `${nombre}.csv`, new Blob(['\ufeff' + contenido.join('\r\n')], { type: 'text/csv;charset=utf-8' }))
}

function descargarBlob(nombre, blob) {
  const url = URL.createObjectURL(blob)
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = nombre
  enlace.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const xmlEscape = value => String(value ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&apos;')

// Small dependency-free XLSX writer: one worksheet with readable text/numeric cells.
export function descargarExcel(nombre, columnas, filas, metadatos = []) {
  const matrix = [
    ...metadatos.map(linea => [linea]),
    columnas.map(col => col.label),
    ...filas.map(fila => columnas.map(col => cellValue(col, fila)))
  ]
  const rowsXml = matrix.map((row, rowIndex) => {
    const cells = row.map((value, colIndex) => {
      const ref = `${columnName(colIndex + 1)}${rowIndex + 1}`
      if (typeof value === 'number' && Number.isFinite(value)) return `<c r="${ref}"><v>${value}</v></c>`
      return `<c r="${ref}" t="inlineStr"><is><t xml:space="preserve">${xmlEscape(value)}</t></is></c>`
    }).join('')
    return `<row r="${rowIndex + 1}">${cells}</row>`
  }).join('')
  const files = {
    '[Content_Types].xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
    '_rels/.rels': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
    'xl/workbook.xml': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Reporte" sheetId="1" r:id="rId1"/></sheets></workbook>',
    'xl/_rels/workbook.xml.rels': '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
    'xl/worksheets/sheet1.xml': `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>${rowsXml}</sheetData></worksheet>`
  }
  descargarBlob(nombre.endsWith('.xlsx') ? nombre : `${nombre}.xlsx`, new Blob([zipStore(files)], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }))
}

function columnName(number) {
  let name = ''
  while (number) { const digit = (number - 1) % 26; name = String.fromCharCode(65 + digit) + name; number = Math.floor((number - 1) / 26) }
  return name
}

function zipStore(files) {
  const encoder = new TextEncoder()
  const local = [], central = []
  let offset = 0
  for (const [name, contents] of Object.entries(files)) {
    const filename = encoder.encode(name), data = encoder.encode(contents), crc = crc32(data)
    const header = new Uint8Array(30 + filename.length), view = new DataView(header.buffer)
    view.setUint32(0, 0x04034b50, true); view.setUint16(4, 20, true); view.setUint16(6, 0x0800, true)
    view.setUint32(14, crc, true); view.setUint32(18, data.length, true); view.setUint32(22, data.length, true)
    view.setUint16(26, filename.length, true); header.set(filename, 30)
    local.push(header, data)
    const dir = new Uint8Array(46 + filename.length), dv = new DataView(dir.buffer)
    dv.setUint32(0, 0x02014b50, true); dv.setUint16(4, 20, true); dv.setUint16(6, 20, true); dv.setUint16(8, 0x0800, true)
    dv.setUint32(16, crc, true); dv.setUint32(20, data.length, true); dv.setUint32(24, data.length, true)
    dv.setUint16(28, filename.length, true); dv.setUint32(42, offset, true); dir.set(filename, 46)
    central.push(dir); offset += header.length + data.length
  }
  const directorySize = central.reduce((sum, part) => sum + part.length, 0)
  const end = new Uint8Array(22), view = new DataView(end.buffer)
  view.setUint32(0, 0x06054b50, true); view.setUint16(8, central.length, true); view.setUint16(10, central.length, true)
  view.setUint32(12, directorySize, true); view.setUint32(16, offset, true)
  return new Blob([...local, ...central, end])
}

function crc32(bytes) {
  let crc = 0xffffffff
  for (const byte of bytes) { crc ^= byte; for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0) }
  return (crc ^ 0xffffffff) >>> 0
}

export function imprimirReporte({ titulo, subtitulo = '', filtros = [], columnas, filas, nota = '' }) {
  const frame = document.createElement('iframe')
  frame.setAttribute('aria-hidden', 'true')
  Object.assign(frame.style, { position: 'fixed', width: '1100px', height: '750px', border: '0', left: '-12000px', top: '0' })
  document.body.appendChild(frame)
  const doc = frame.contentDocument
  const filtrosHtml = filtros.filter(Boolean).map(item => `<span>${xmlEscape(item)}</span>`).join('')
  const headers = columnas.map(col => `<th>${xmlEscape(col.label)}</th>`).join('')
  const body = filas.length
    ? filas.map(row => `<tr>${columnas.map(col => `<td>${xmlEscape(cellValue(col, row))}</td>`).join('')}</tr>`).join('')
    : `<tr><td colspan="${columnas.length}" class="empty">No hay datos para los filtros seleccionados.</td></tr>`
  doc.open()
  doc.write(`<!doctype html><html lang="es"><head><meta charset="utf-8"><title>${xmlEscape(titulo)}</title><style>
    @page{size:landscape;margin:14mm 12mm}*{box-sizing:border-box}body{font:11px Arial,sans-serif;color:#172033;margin:0}header{border-bottom:2px solid #087f73;padding-bottom:10px;margin-bottom:12px}h1{font-size:19px;margin:0 0 4px}p{margin:3px 0;color:#475569}.filters{display:flex;flex-wrap:wrap;gap:5px 14px;margin-top:7px;font-size:10px}.filters span{border:1px solid #cbd5e1;border-radius:3px;padding:3px 6px}table{width:100%;border-collapse:collapse}thead{display:table-header-group}th{background:#e8f3f2;text-align:left;color:#173b43;font-weight:700}th,td{border:1px solid #cbd5e1;padding:5px 6px;vertical-align:top;overflow-wrap:anywhere}tr{break-inside:avoid}.empty{text-align:center;padding:20px;color:#64748b}footer{margin-top:10px;font-size:9px;color:#64748b}@media print{body{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
    </style></head><body><header><h1>${xmlEscape(titulo)}</h1><p>${xmlEscape(subtitulo)}</p><div class="filters">${filtrosHtml}</div></header><table><thead><tr>${headers}</tr></thead><tbody>${body}</tbody></table>${nota ? `<footer>${xmlEscape(nota)}</footer>` : ''}</body></html>`)
  doc.close()
  frame.contentWindow.addEventListener('afterprint', () => frame.remove(), { once: true })
  frame.contentWindow.focus()
  window.setTimeout(() => {
    frame.contentWindow.print()
  }, 250)
}

// Kept for older callers; reports should use imprimirReporte with their data.
export function imprimirPdf() { window.print() }
