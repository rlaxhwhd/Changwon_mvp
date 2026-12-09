import { useEffect, useState } from 'react'
import visual from '../assets/img/intro-visual.png'

/* 센터소개 정적 화면 — 마크업·문구는 현행 ItCt040L.do·InCt080L.do 그대로(2026-12-09). */

export function CenterIntro() {
  return (
    <div className="content intro">
      <div><img src={visual} alt="" /></div>
      <div className="-txt-box">
        <h2 className="-tit">국립창원대학교 <br className="mo-ver" />대학일자리플러스센터에 <br />방문하신 것을 환영합니다.</h2>
        <p>대학일자리플러스센터사업은 고용노동부와 지자체, 대학이 협력하여 <br className="pc-ver" />청년에게 진로·취업 상담과 취업 준비를 원스톱으로 제공하는 사업입니다.</p>
        <p>국립창원대학교 대학일자리플러스센터는 <br className="pc-ver" />청년특화 원스톱 취업지원 인프라 구축을 통해 청년 직업탐색 및 전문상담 지원, <br className="pc-ver" />취업컨설팅 및 일자리 매칭 서비스 제공, 청년정책 체감도 제고, <br className="pc-ver" />지역청년 고용거버넌스 기반 고용지원 서비스를 제공하고 있습니다.</p>
        <p>우리 센터는 재학생과 졸업생뿐만 아니라 취업을 원하는 청년 누구에게나 열려있으니, <br className="pc-ver" />여러분들의 많은 참여 기다리고 있겠습니다.</p>
        <p>항상 여러분들의 꿈을 응원합니다.</p>
      </div>
    </div>
  )
}

/* 카카오 약도 — 현행과 같은 roughmap(key 2n7wg). 로더가 document.write 로 본 스크립트를 넣으므로
   그 한 번만 script 태그로 바꿔 붙인다. */
type Lander = new (options: { timestamp: string; key: string; mapHeight: string }) => { render(): void }
declare global { interface Window { daum?: { roughmap?: { Lander?: Lander } } } }

const MAP_TIMESTAMP = '1740964626916'
let landerPromise: Promise<Lander> | null = null

function loadLander(): Promise<Lander> {
  landerPromise ??= new Promise<Lander>((resolve, reject) => {
    const write = document.write
    const fail = () => { document.write = write; landerPromise = null; reject(new Error('roughmap')) }
    document.write = (...html: string[]) => {
      document.write = write
      const src = /src="([^"]+)"/.exec(html.join(''))?.[1]
      if (!src) return fail()
      const lander = document.createElement('script')
      lander.charset = 'UTF-8'
      lander.src = src
      lander.onload = () => { const L = window.daum?.roughmap?.Lander; if (L) resolve(L); else fail() }
      lander.onerror = fail
      document.head.append(lander)
    }
    const loader = document.createElement('script')
    loader.charset = 'UTF-8'
    loader.src = 'https://ssl.daumcdn.net/dmaps/map_js_init/roughmapLoader.js'
    loader.onerror = fail
    document.head.append(loader)
  })
  return landerPromise
}

function RoughMap() {
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let alive = true
    const box = document.getElementById(`daumRoughmapContainer${MAP_TIMESTAMP}`)
    loadLander()
      .then(Lander => { if (alive) new Lander({ timestamp: MAP_TIMESTAMP, key: '2n7wg', mapHeight: '402' }).render() })
      .catch(() => { if (alive) setFailed(true) })
    return () => { alive = false; if (box) box.innerHTML = '' }
  }, [])
  return (
    <div className="map">
      <div id={`daumRoughmapContainer${MAP_TIMESTAMP}`} className="root_daum_roughmap root_daum_roughmap_landing" style={{ width: '100%' }} />
      {failed && (
        <a className="-map-fallback" href={`https://map.kakao.com/?q=${encodeURIComponent('국립창원대학교 사림관')}`} target="_blank" rel="noreferrer">카카오맵에서 보기</a>
      )}
    </div>
  )
}

export function CenterLocation() {
  return (
    <div className="content depth01-03">
      <RoughMap />
      <div className="gray-box -img">
        <div>
          <strong className="-tit">국립창원대학교 취업전략센터</strong>
          <div className="-cont">51140 경남 창원시 의창구 창원대학로 20 국립창원대학교사림관(6호관) 2층</div>
        </div>
      </div>
    </div>
  )
}
