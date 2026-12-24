import { useEffect, useRef, useState } from "react";
import "./course-nav.css";

const items = [
  ["trend", "V1 趋势"],
  ["topic", "V2 主题"],
  ["events", "事件分析"],
  ["terms", "V3 词项"],
  ["tone", "V4 情感"],
  ["network", "V5 社区"],
  ["evidence", "V6 证据"],
  ["extra", "补充分析"],
  ["notes", "数据说明"],
];

export default function CourseNav() {
  const [active, setActive] = useState("trend");
  const nav = useRef<HTMLElement>(null);
  useEffect(() => {
    const sections = items.map(([id]) =>
      document.getElementById("course-" + id),
    );
    const track = () => {
      let current = 0;
      sections.forEach((el, i) => {
        if (el && el.getBoundingClientRect().top <= 91) current = i;
      });
      if (
        window.innerHeight + window.scrollY >=
        document.documentElement.scrollHeight - 3
      )
        current = items.length - 1;
      setActive(items[current][0]);
    };
    track();
    const observer = new ResizeObserver(track);
    sections.forEach((el) => {
      if (el) observer.observe(el);
    });
    window.addEventListener("scroll", track, { passive: true });
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", track);
    };
  }, []);
  useEffect(() => {
    const item = nav.current?.querySelector<HTMLElement>(
      '[aria-current="location"]',
    );
    if (item?.parentElement) {
      const bar = item.parentElement;
      bar.scrollLeft =
        item.offsetLeft - (bar.clientWidth - item.offsetWidth) / 2;
    }
  }, [active]);
  return (
    <nav ref={nav} className="course-nav" aria-label="分析模块">
      <div>
        {items.map(([id, label]) => (
          <button
            key={id}
            aria-current={active === id ? "location" : undefined}
            onClick={() =>
              document
                .getElementById("course-" + id)
                ?.scrollIntoView({ block: "start" })
            }
          >
            {label}
          </button>
        ))}
      </div>
      <button onClick={() => window.scrollTo({ top: 0 })}>↑ 顶部</button>
    </nav>
  );
}
