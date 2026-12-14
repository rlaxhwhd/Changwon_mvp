import { api } from './api'
import sealUrl from './assets/certificate-seal.png'

/**
 * 비교과 참여인증서 — 현행 드림캐치 증서(제 YYYY-N 호 양식)를 그대로 그려 PDF 로 내려받는다.
 * 번호·내용은 서버 발급 대장(dc.program_certificate, 205)이 정하고, 화면은 그 값으로 그리기만 한다.
 * 학생(v2 /program/status)·교직원(선발자 관리 탭)이 같은 함수를 쓴다.
 */
export interface ProgramCertificate {
  number: string
  issuedAt: string
  programTitle: string
  runStart: string
  runEnd: string
  studentName: string
  studentMajor: string
  studentNo: string
  completionHours: number | null
}

export function issueProgramCertificate(programId: string, studentId: string) {
  return api<ProgramCertificate>(`/programs/${encodeURIComponent(programId)}/certificates/${encodeURIComponent(studentId)}`, { method: 'POST' })
}

// A4 300dpi. 좌표는 원본 증서 PDF(595×842pt)를 918px 폭으로 본 값에 배율을 곱한다.
const W = 2480, H = 3508, K = W / 918
const FONT = '"Gungsuh", "궁서", "GungsuhChe", "Batang", "바탕", serif'

function loadImage(src: string) {
  return new Promise<HTMLImageElement>((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = () => reject(new Error('인증서 도장 이미지를 불러오지 못했습니다.'))
    img.src = src
  })
}

/** 글자 사이를 벌려 쓴다(원본 증서의 자간). */
function spaced(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, gap: number) {
  let cx = x
  for (const ch of text) { ctx.fillText(ch, cx, y); cx += ctx.measureText(ch).width + gap }
  return cx
}
const spacedWidth = (ctx: CanvasRenderingContext2D, text: string, gap: number) =>
  [...text].reduce((w, ch) => w + ctx.measureText(ch).width + gap, 0) - gap

function wrap(ctx: CanvasRenderingContext2D, text: string, width: number, gap: number, indent: number) {
  const lines: string[] = []
  let line = ''
  for (const ch of text) {
    const limit = lines.length ? width : width - indent
    if (spacedWidth(ctx, line + ch, gap) > limit && line) { lines.push(line); line = ch.trimStart() } else line += ch
  }
  if (line) lines.push(line)
  return lines
}

async function draw(c: ProgramCertificate) {
  await document.fonts?.ready
  const canvas = document.createElement('canvas')
  canvas.width = W; canvas.height = H
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H)
  ctx.fillStyle = '#555'; ctx.strokeStyle = '#777'; ctx.lineWidth = 2 * K
  ctx.beginPath(); ctx.roundRect(70 * K, 82 * K, 782 * K, 1092 * K, 18 * K); ctx.stroke()
  ctx.textBaseline = 'middle'

  ctx.font = `${13 * K}px ${FONT}`
  ctx.fillText(`제 ${c.number} 호`, 93 * K, 115 * K)

  ctx.font = `${50 * K}px ${FONT}`
  const title = '비교과프로그램 참여인증서'
  spaced(ctx, title, (W - spacedWidth(ctx, title, 8 * K)) / 2, 243 * K, 8 * K)

  const period = [c.runStart, c.runEnd].filter(Boolean).join(' ~ ')
  const rows: [string, string][] = [
    ['프로그램', c.programTitle], ['운영기간', period || '-'], ['성명', c.studentName],
    ['학과(부)', c.studentMajor || '-'], ['학번', c.studentNo || '-'],
    ['수료시간', c.completionHours == null ? '-' : `${c.completionHours} 시간`],
  ]
  ctx.font = `${18 * K}px ${FONT}`
  const labelWidth = 96 * K
  rows.forEach(([label, value], i) => {
    const y = (375 + i * 32) * K
    const chars = [...label]
    const gap = chars.length > 1 ? (labelWidth - chars.reduce((w, ch) => w + ctx.measureText(ch).width, 0)) / (chars.length - 1) : 0
    spaced(ctx, label, 118 * K, y, gap)
    ctx.fillText(':', 236 * K, y)
    ctx.fillText(value, 260 * K, y)
  })

  ctx.font = `${20 * K}px ${FONT}`
  const plain = c.programTitle.replace(/\s*\(\d+회차\)$/, '')
  const body = `위 학생은 국립창원대학교 취업전략센터에서 주관하는 ${plain} 활동을 충실하게 수행하였으므로 이 증서를 수여합니다.`
  const gap = 6 * K
  wrap(ctx, body, 595 * K, gap, 22 * K).forEach((line, i) => spaced(ctx, line, (i ? 165 : 187) * K, (672 + i * 39) * K, gap))

  const issued = new Date(c.issuedAt)
  const date = new Intl.DateTimeFormat('ko-KR', { year: 'numeric', month: 'long', day: 'numeric', timeZone: 'Asia/Seoul' }).format(issued)
  ctx.font = `${18 * K}px ${FONT}`
  ctx.textAlign = 'center'; ctx.fillText(date, W / 2, 943 * K); ctx.textAlign = 'left'

  ctx.font = `${36 * K}px ${FONT}`
  const signer = '국립창원대학교 취업전략센터장'
  const signerX = (W - spacedWidth(ctx, signer, 2 * K)) / 2 - 20 * K
  const end = spaced(ctx, signer, signerX, 1023 * K, 2 * K)
  const seal = await loadImage(sealUrl)
  ctx.drawImage(seal, end - 40 * K, 995 * K, 86 * K, 86 * K)
  return canvas
}

/** JPEG 한 장을 A4 한 쪽에 꽉 채운 최소 PDF. 외부 라이브러리 없이 만든다. */
function jpegToPdf(jpeg: Uint8Array, width: number, height: number) {
  const enc = new TextEncoder()
  const parts: Uint8Array[] = []
  const offsets: number[] = []
  let length = 0
  const push = (chunk: string | Uint8Array) => { const b = typeof chunk === 'string' ? enc.encode(chunk) : chunk; parts.push(b); length += b.length }
  const obj = (n: number, body: string) => { offsets[n] = length; push(`${n} 0 obj\n${body}\nendobj\n`) }
  push('%PDF-1.4\n')
  const pw = 595.28, ph = 841.89
  obj(1, '<< /Type /Catalog /Pages 2 0 R >>')
  obj(2, '<< /Type /Pages /Kids [3 0 R] /Count 1 >>')
  obj(3, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${pw} ${ph}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>`)
  offsets[4] = length
  push(`4 0 obj\n<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`)
  push(jpeg); push('\nendstream\nendobj\n')
  const content = `q ${pw} 0 0 ${ph} 0 0 cm /Im0 Do Q`
  obj(5, `<< /Length ${content.length} >>\nstream\n${content}\nendstream`)
  const xref = length
  push(`xref\n0 6\n0000000000 65535 f \n${[1, 2, 3, 4, 5].map(n => `${String(offsets[n]).padStart(10, '0')} 00000 n \n`).join('')}`)
  push(`trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`)
  return new Blob(parts as BlobPart[], { type: 'application/pdf' })
}

/** 발급(또는 저장된 증서 재조회) → 그리기 → PDF 다운로드. */
export async function downloadProgramCertificate(programId: string, studentId: string) {
  const cert = await issueProgramCertificate(programId, studentId)
  const canvas = await draw(cert)
  const blob = await new Promise<Blob>((resolve, reject) =>
    canvas.toBlob(b => (b ? resolve(b) : reject(new Error('인증서를 만들지 못했습니다.'))), 'image/jpeg', 0.92))
  const pdf = jpegToPdf(new Uint8Array(await blob.arrayBuffer()), W, H)
  const url = URL.createObjectURL(pdf)
  const a = document.createElement('a')
  a.href = url
  a.download = `참여인증서_${cert.studentNo || cert.studentName}_${cert.number}.pdf`
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
