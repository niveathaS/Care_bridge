import "./NeedIcon.css";

export default function NeedIcon({ name, className = "" }) {
    const drawings = {
        water: <>
            <path d="M8 42c1-9 6-14 14-16M15 15C14 7 20 3 27 5c6 1 9 5 9 10l3 5-4 2-1 4c-3 3-7 3-11 1l-2 4" />
            <path d="M15 15c5 0 10-4 12-8M29 15h2M36 17l7-2-2 10-6 1M22 35l7 5 7-13" />
        </>,
        help: <>
            <path d="M24 3l16 6v13c0 10-7 18-16 23C15 40 8 32 8 22V9z" />
            <path d="M20 13h8v6h6v8h-6v6h-8v-6h-6v-8h6z" />
        </>,
        discomfort: <>
            <circle cx="24" cy="10" r="5" />
            <path d="M14 40v-9l3-12c4-4 10-4 14 0l3 12v9M18 24l6 5 6-5M24 29v10" />
            <path d="m7 19 3 3-3 3m34-6-3 3 3 3" />
        </>,
        reposition: <>
            <path d="M5 20v20M43 29v11M5 33h38M7 27h36v6" />
            <circle cx="12" cy="23" r="4" />
            <path d="M17 26l6-7 8 5 8 2M17 27h10M23 10h17m-5-5 5 5-5 5" />
        </>,
        toilet: <>
            <path d="M9 8h10v14H9zM19 19h20v4H19M12 23h27c0 7-5 12-13 13l2 5H15l3-8c-4-2-6-5-6-10z" />
            <path d="M12 12h4" />
        </>,
        hunger: <>
            <circle cx="25" cy="24" r="12" />
            <circle cx="25" cy="24" r="7" />
            <path d="M5 7v12c0 3 2 4 4 4s4-1 4-4V7M9 7v34M43 7c-4 4-5 10-5 17h5m0-17v34" />
        </>,
    };
    return <svg className={className} viewBox="0 0 48 48" fill="none" stroke="currentColor"
        strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {drawings[name]}
    </svg>;
}
