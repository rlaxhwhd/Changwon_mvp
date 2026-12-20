import type { Program } from '../../../src_admin/data/schema/program'
import { categoryLabel } from '../../../src_admin/data/schema/program'
import { activeRound, programAudiences, programDdayLabel, programNoticeState, programNoticeStateLabel, programSelectionStatus } from '../../../src_admin/data/programs'
import { useProtectedImage } from '../../../shared/useProtectedImage'
import './ProgramCardGrid.css'

interface Props {
  programs: Program[]
  onSelect: (id: string) => void
  wished?: Set<string>
  onToggleWish?: (id: string) => void
}

/** 썸네일 — 서버가 이미지 주소만 주므로 카드마다 따로 읽는다(훅은 반복문 안에서 못 쓴다). */
function ProgramThumb({ src }: { src?: string }) {
  const { url } = useProtectedImage(src)
  return url ? <><img className="pcg-thumb-bg" src={url} alt="" aria-hidden="true" /><img className="pcg-thumb-img" src={url} alt="" /></> : <i className="fa-solid fa-image" aria-hidden="true" />
}

export default function ProgramCardGrid({ programs, onSelect, wished, onToggleWish }: Props) {
  return (
    <div className="pcg-grid">
      {programs.map(program => {
        const isWished = wished?.has(program.id) ?? false
        // 다회차 공고는 지금 열린(또는 다음) 회차의 기간을 카드에 보인다 — 지난 1차 마감으로 '마감'이 뜨지 않게.
        const round = activeRound(program)
        // 정원이 찬 공고는 남은 날 대신 「모집완료」를 보인다 — 날짜가 남아도 신청할 수 없다.
        const dDay = programNoticeState(program) === 'FULL' ? programNoticeStateLabel('FULL')
          : programDdayLabel({ status: program.status, endDate: round.endDate, endTime: round.endTime })
        const audiences = programAudiences(program)

        return (
          <article key={program.id} className="pcg-card" data-cat={program.category}>
            <button
              type="button"
              className="pcg-select"
              onClick={() => onSelect(program.id)}
              aria-label={`${program.title} 상세 보기`}
            >
              <div className="pcg-thumb">
                <ProgramThumb src={program.image} />
                <span className="pcg-tags">
                  {(program.sessions ?? 1) > 1 && <span className="pcg-rounds">다회차</span>}
                  {audiences.length > 0 && (
                    <span className="pcg-audiences">
                      {audiences.map(a => <span key={a.value} className="pcg-audience">{a.label}</span>)}
                    </span>
                  )}
                </span>
              </div>
              <div className="pcg-body">
                <div className="pcg-badges">
                  <span className="pcg-category">{categoryLabel(program.category)}</span>
                  <span className="pcg-dday">{dDay}</span>
                  {/* 상단 고정 표시 — 상태값 줄의 오른쪽 끝. 썸네일 높이와 무관하게 같은 줄에 선다. */}
                  {program.pinned && (
                    <span className="pcg-pin" title="상단 고정" aria-label="상단 고정">
                      <i className="fa-solid fa-thumbtack" aria-hidden="true" />
                    </span>
                  )}
                </div>
                <h2 className="pcg-title">{program.title}</h2>
                <p className="pcg-desc">{program.desc}</p>
                <div className="pcg-meta">
                  <span><i className="fa-regular fa-calendar" aria-hidden="true" /> 모집기간 {round.startDate} ~ {round.endDate}</span>
                  {round.runStartDate && round.runEndDate && (
                    <span><i className="fa-solid fa-calendar-check" aria-hidden="true" /> 진행기간 {round.runStartDate} ~ {round.runEndDate}</span>
                  )}
                  <span><i className="fa-solid fa-users" aria-hidden="true" /> 모집인원 : {programSelectionStatus(program)} ({round.selectionMethod === 'FIRST_COME' ? '선착순 선발' : '심사 후 선발'})</span>
                </div>
              </div>
            </button>
            {onToggleWish && (
              <button
                type="button"
                className={`pcg-wish${isWished ? ' active' : ''}`}
                onClick={() => onToggleWish(program.id)}
                title={isWished ? '찜 해제' : '찜하기'}
                aria-label={isWished ? '찜 해제' : '찜하기'}
                aria-pressed={isWished}
              >
                <i className={isWished ? 'fa-solid fa-heart' : 'fa-regular fa-heart'} />
              </button>
            )}
          </article>
        )
      })}
    </div>
  )
}
