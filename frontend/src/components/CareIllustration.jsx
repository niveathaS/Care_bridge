export default function CareIllustration() {
    return <svg className="care-illustration" viewBox="0 0 560 250" aria-hidden="true">
        <defs>
            <linearGradient id="care-bed" x1="0" y1="0" x2="1" y2="1">
                <stop stopColor="#bce6e3" /><stop offset="1" stopColor="#68b5b2" />
            </linearGradient>
            <linearGradient id="care-uniform" x1="0" y1="0" x2="1" y2="1">
                <stop stopColor="#397f88" /><stop offset="1" stopColor="#12535f" />
            </linearGradient>
        </defs>
        <g fill="none" stroke="#7eaaa9" strokeWidth="1" opacity=".42">
            <circle cx="265" cy="133" r="111" /><circle cx="265" cy="133" r="94" />
            <path d="M18 211h522M33 40h35m-17-17v34M496 52h24m-12-12v24" />
        </g>
        <g stroke="#2b5962" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round">
            <rect x="42" y="80" width="104" height="65" rx="10" fill="#e4f2f0" />
            <rect x="50" y="88" width="88" height="45" rx="5" fill="#265a63" />
            <path d="M57 112h14l5-10 8 20 7-14 5 4h33" fill="none" stroke="#90e4cf" />
            <path d="M94 145v49m-17 0h34" fill="none" />
            <path d="M143 163l30-22 44 18-15 20z" fill="#e7f4f2" />
            <path d="M175 135c-10 6-14 18-10 26 6 9 24 8 32-1l-7-18z" fill="#edb99b" />
            <path d="M164 153c-5-17 5-30 21-30 11 0 20 7 22 17-10 1-19-2-24-8-3 10-10 15-19 21z" fill="#425b60" />
            <path d="M199 155c17-8 32-6 47 0l37 13 58 1 22 20H193z" fill="url(#care-bed)" />
            <path d="M139 173l30 17h205v-14l-22-9H163z" fill="#d4e9e7" />
            <path d="M139 160v40m30-10v21m205-21v21M139 198h235" fill="none" />
            <circle cx="169" cy="214" r="5" fill="#527b81" /><circle cx="374" cy="214" r="5" fill="#527b81" />
            <path d="M404 144l-4 62h17l8-43 8 43h17l-5-63z" fill="#355c68" />
            <path d="M400 206l-7 9h25v-9m15 0v9h25l-8-9" fill="#244854" />
            <path d="M403 87c-12 7-19 23-24 40l-23 19 7 9 33-18 9-16" fill="#edb99b" />
            <path d="M401 86c10-7 30-7 42 0 9 13 12 34 10 62h-56z" fill="url(#care-uniform)" />
            <path d="M414 86l8 13 9-13M433 108h10v9h-10z" fill="none" stroke="#a2d4d2" />
            <path d="M416 74v13c4 8 12 8 16 0V73" fill="#edb99b" />
            <path d="M406 52c0-13 8-22 19-22 14 0 23 12 20 26-2 15-10 23-20 23-11 0-19-12-19-27z" fill="#edb99b" />
            <path d="M406 53c-5-16 4-28 20-28 15 0 23 10 21 25-5-2-10-7-13-13-8 9-17 13-28 16z" fill="#425b60" />
        </g>
        <g transform="translate(245 29)">
            <rect x="0" y="0" width="114" height="49" rx="12" fill="#fff" stroke="#9cc6c1" />
            <circle cx="24" cy="24" r="12" fill="#d9f0e3" />
            <path d="M18 24l4 4 8-9" fill="none" stroke="#20734d" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M45 19h49m-49 10h34" stroke="#6b9598" strokeWidth="3" strokeLinecap="round" />
        </g>
    </svg>;
}
