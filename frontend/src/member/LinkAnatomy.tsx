import { useState } from "react";

const NETS = [
  { name: "쿠팡 파트너스", url: "https://link.coupang.com/re/AFFSDP", param: "lptag", eg: "AF1234567" },
  { name: "Amazon", url: "https://www.amazon.com/dp/상품번호", param: "tag", eg: "myshop-20" },
  { name: "ClickBank", url: "https://hop.clickbank.net/", param: "affiliate", eg: "mynick" },
  { name: "Travelpayouts", url: "https://www.aviasales.com/search/SEL1512TYO1", param: "marker", eg: "123456" },
];

/** 링크 원리 — 코드를 직접 넣어 보면서 수수료가 왜 내 것이 되는지 이해한다. */
export function LinkAnatomy() {
  const [i, setI] = useState(0), [code, setCode] = useState("");
  const n = NETS[i], v = code.trim().replace(/\s+/g, "") || n.eg;
  return (
    <section className="anatomy" id="how">
      <div className="wrap">
        <div className="anatomy-head">
          <h2>수수료는 링크 끝에<br />붙은 이름표가 정합니다</h2>
          <p>제휴 네트워크에서 받은 코드를 한 번만 등록하면, 그 네트워크의 상품 링크마다 자동으로 붙습니다. 직접 넣어 보세요.</p>
        </div>
        <div className="anatomy-try">
          <label>제휴 네트워크
            <select value={i} onChange={(e) => { setI(+e.target.value); setCode(""); }}>
              {NETS.map((x, j) => <option key={x.name} value={j}>{x.name}</option>)}
            </select>
          </label>
          <label>내 제휴코드
            <input value={code} onChange={(e) => setCode(e.target.value)} placeholder={n.eg} maxLength={28} spellCheck={false} autoComplete="off" />
          </label>
        </div>
        <p className="anatomy-url" aria-live="polite">
          <span>{n.url}?</span><span className="anatomy-param">{n.param}=</span><mark key={v}>{v}</mark>
        </p>
        <ol className="anatomy-steps">
          <li><b>방문자가 누릅니다</b>내 코드가 붙은 링크로 판매처에 도착합니다.</li>
          <li><b>네트워크가 확인합니다</b>구매가 일어나면 코드를 보고 누구의 손님인지 기록합니다.</li>
          <li><b>내 계정으로 지급됩니다</b>수수료는 네트워크가 내 제휴 계정에 직접 넣습니다.</li>
        </ol>
      </div>
    </section>
  );
}
