import { useId } from "react";
import "./NeedIcon.css";
import "./NeedIllustration.css";

export default function NeedIllustration({ name }) {
    const id = useId();
    const paint = suffix => "url(#" + id + "-" + suffix + ")";
    const fill = paint("body");
    const liquid = paint("liquid");
    const drawings = {
        water: <>
            <circle cx="56" cy="42" r="35" fill="var(--illustration-shine)" opacity=".42" stroke="none" />
            <ellipse cx="53" cy="78" rx="31" ry="3" fill="var(--illustration-mid)" opacity=".35" stroke="none" />
            <path d="M17 76c2-13 12-25 26-29l17 1c12 6 19 15 23 28z" fill={liquid} />
            <path d="M43 39l-3 11c4 6 13 9 20 2l4-13z" fill={paint("skin")} stroke="#895c48" />
            <path d="M35 24C35 12 45 5 58 6c12 1 19 9 19 21l4 6q1 2-4 3l-2 6q-4 5-13 4c-14-2-27-10-27-22z"
                fill={paint("skin")} stroke="#895c48" />
            <path d="M35 28C30 16 38 5 51 4c12-2 23 4 26 15-8 0-14-3-19-8-3 9-10 15-18 18l1 7c-3 0-5-3-6-8z"
                fill={paint("hair")} stroke="#29433e" />
            <path d="M41 28c-5-3-7 3-3 7l5 2m22-13 5 1m-3 3h2m4 10 4-1"
                fill="none" stroke="#895c48" strokeWidth="1.6" />
            <path d="M24 65c5-7 11-11 18-14l13 11-9 14H19" fill={fill} />
            <path d="M38 54l14 10" fill="none" stroke="var(--illustration-shine)" strokeWidth="2" />
            <g transform="rotate(-30 85 33)">
                <path d="M76 22h19l-3 22H79z" fill={fill} />
                <path d="M78 31c5-2 10 2 15 0l-2 11H80z" fill={liquid} stroke="none" />
                <ellipse cx="85.5" cy="22" rx="9.5" ry="2.4" fill="var(--illustration-shine)" strokeWidth="1.5" />
                <path d="M80 27l2 13" fill="none" stroke="#fff" strokeWidth="1.6" />
            </g>
            <path d="M47 62c4-3 8-2 12 1l10 8 13-21 8 4-15 24c-3 5-8 6-12 3L46 72z"
                fill={paint("skin")} stroke="#895c48" />
            <path d="M81 52l1-7 4-6c2-3 5-1 3 2l-2 4 5-4c3-2 5 1 2 4l-6 9z"
                fill={paint("skin")} stroke="#895c48" strokeWidth="1.6" />
        </>,
        help: <>
            <ellipse cx="56" cy="74" rx="24" ry="4" fill="var(--illustration-mid)" opacity=".4" stroke="none" />
            <path d="M56 7l25 9v20c0 17-10 29-25 37-15-8-25-20-25-37V16z" fill={fill} />
            <path d="M56 13l19 7v16c0 13-7 23-19 30-12-7-19-17-19-30V20z" fill={liquid} stroke="none" />
            <path d="M50 23h12v10h10v12H62v10H50V45H40V33h10z" fill="#fff" stroke="none" />
            <path d="M20 22l5 3m-8 9h6m69-12-5 3m8 9h-6" fill="none" strokeWidth="2" />
        </>,
        discomfort: <>
            <ellipse cx="56" cy="75" rx="25" ry="3" fill="var(--illustration-mid)" opacity=".4" stroke="none" />
            <circle cx="56" cy="18" r="10" fill={fill} />
            <path d="M32 69V50l7-15c9-8 25-8 34 0l7 15v19z" fill={fill} />
            <path d="M43 40l13 11 13-11m-13 11v16" fill="none" />
            <path d="m19 35 6 6-6 6m74-12-6 6 6 6" fill="none" />
        </>,
        reposition: <>
            <ellipse cx="55" cy="75" rx="35" ry="3" fill="var(--illustration-mid)" opacity=".4" stroke="none" />
            <path d="M17 39v32m78-27v27M17 60h78v-9H17" fill={fill} />
            <circle cx="32" cy="43" r="8" fill={fill} />
            <path d="m41 51 13-19 15 13 17 6z" fill={liquid} />
            <path d="M48 18h35m-8-8 8 8-8 8" fill="none" />
        </>,
        toilet: <>
            <ellipse cx="56" cy="75" rx="25" ry="3" fill="var(--illustration-mid)" opacity=".4" stroke="none" />
            <path d="M26 13h20v28H26z" fill={fill} />
            <path d="M30 18h12M43 35h38v7H43" fill="none" />
            <path d="M30 42h51c0 11-8 18-21 21l4 7H40l5-12c-8-4-13-9-15-16z" fill={fill} />
            <path d="M38 46h34" stroke="#fff" opacity=".8" fill="none" />
        </>,
        hunger: <>
            <ellipse cx="56" cy="75" rx="32" ry="3" fill="var(--illustration-mid)" opacity=".4" stroke="none" />
            <circle cx="56" cy="41" r="25" fill={fill} />
            <circle cx="56" cy="41" r="17" fill={liquid} strokeWidth="1.6" />
            <path d="M24 15v25c0 4 7 4 7 0V15m-3 0v52m58-52c-6 8-9 17-9 28h9m0-28v52" fill="none" />
        </>,
    };
    return <svg className="need-illustration" viewBox="0 0 112 84" aria-hidden="true">
        <defs>
            <linearGradient id={id + "-hair"} x1="0" y1="0" x2="1" y2="1">
                <stop stopColor="#4d625b" />
                <stop offset="1" stopColor="#253b35" />
            </linearGradient>
            <linearGradient id={id + "-skin"} x1="0" y1="0" x2="1" y2="1">
                <stop stopColor="#ffe0c2" />
                <stop offset="1" stopColor="#d99b73" />
            </linearGradient>
            <linearGradient id={id + "-body"} x1="0" y1="0" x2=".85" y2="1">
                <stop stopColor="var(--illustration-shine)" />
                <stop offset="1" stopColor="var(--illustration-mid)" />
            </linearGradient>
            <linearGradient id={id + "-liquid"} x1="0" y1="0" x2="1" y2="1">
                <stop stopColor="var(--illustration-mid)" />
                <stop offset="1" stopColor="var(--need-strong)" />
            </linearGradient>
        </defs>
        <g stroke="var(--need-ink)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            {drawings[name]}
        </g>
    </svg>;
}
