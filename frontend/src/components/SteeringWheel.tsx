import { formatGear } from "../utils/format";

interface SteeringWheelProps {
  steer: number;
  steeringLockDeg?: number;
  gear: number;
  revLightsPercent: number;
  drs: boolean;
  drsAllowed: boolean;
}

function formatSteerAngle(angleDeg: number): string {
  const rounded = Math.round(angleDeg);
  if (rounded === 0) return "0°";
  if (rounded < 0) return `−${Math.abs(rounded)}°`;
  return `${rounded}°`;
}

export function SteeringWheel({
  steer,
  steeringLockDeg = 360,
  gear,
  revLightsPercent,
  drs,
  drsAllowed,
}: SteeringWheelProps) {
  const clampedSteer = Math.max(-1, Math.min(1, steer));
  const lockDeg = Number.isFinite(steeringLockDeg) && steeringLockDeg > 0 ? steeringLockDeg : 360;
  const angleDeg = clampedSteer * (lockDeg / 2);
  const isWarning = Math.abs(clampedSteer) > 0.9;

  const revPct = Math.max(0, Math.min(100, revLightsPercent));
  const miniLedCount = 9;
  const litMiniLeds = Math.round((revPct / 100) * miniLedCount);

  const drsColor = drs ? "#22c55e" : drsAllowed ? "#eab308" : "#334155";
  const drsTextColor = drs || drsAllowed ? "#0b0e14" : "#64748b";

  return (
    <div className="steering-widget">
      <div className="steering-stage">
        <div
          className="steering-rotator"
          style={{ transform: `rotate(${angleDeg.toFixed(2)}deg)` }}
          aria-label={`Setir ${formatSteerAngle(angleDeg)}`}
        >
          <svg
            viewBox="0 0 220 170"
            className="steering-svg"
            role="img"
            aria-hidden="true"
          >
            <defs>
              <linearGradient id="sw-carbon" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#263044" />
                <stop offset="50%" stopColor="#161c2a" />
                <stop offset="100%" stopColor="#0f1420" />
              </linearGradient>
              <linearGradient id="sw-grip" x1="0%" y1="0%" x2="0%" y2="100%">
                <stop offset="0%" stopColor="#2d3748" />
                <stop offset="100%" stopColor="#1a202c" />
              </linearGradient>
            </defs>

            {/* Bodi utama setir F1 orisinal */}
            <path
              d="M 46 22 Q 110 8 174 22 L 198 40 Q 210 56 206 86 L 200 128 Q 194 148 174 150 L 146 142 Q 134 138 128 150 L 92 150 Q 86 138 74 142 L 46 150 Q 26 148 20 128 L 14 86 Q 10 56 22 40 Z"
              fill="url(#sw-carbon)"
              stroke={isWarning ? "#f97316" : "#3b4863"}
              strokeWidth="2.5"
            />

            {/* Lubang pegangan kiri & kanan */}
            <path
              d="M 38 56 Q 54 52 56 68 L 54 110 Q 52 124 36 122 Q 26 114 28 88 Q 28 62 38 56 Z"
              fill="#0b0e14"
              stroke="#252e42"
              strokeWidth="1.5"
            />
            <path
              d="M 182 56 Q 166 52 164 68 L 166 110 Q 168 124 184 122 Q 194 114 192 88 Q 192 62 182 56 Z"
              fill="#0b0e14"
              stroke="#252e42"
              strokeWidth="1.5"
            />

            {/* Bantalan grip luar */}
            <path
              d="M 21 56 Q 14 84 21 122"
              fill="none"
              stroke="url(#sw-grip)"
              strokeWidth="8"
              strokeLinecap="round"
            />
            <path
              d="M 199 56 Q 206 84 199 122"
              fill="none"
              stroke="url(#sw-grip)"
              strokeWidth="8"
              strokeLinecap="round"
            />

            {/* Penanda atas (12 o'clock marker) */}
            <rect x="107" y="13" width="6" height="8" rx="1.5" fill="#e10600" />

            {/* Rev lights mini di atas layar */}
            <g>
              {Array.from({ length: miniLedCount }, (_, i) => {
                const on = i < litMiniLeds;
                const ledFill = !on
                  ? "#1e293b"
                  : i < 3
                  ? "#22c55e"
                  : i < 6
                  ? "#ef4444"
                  : "#38bdf8";
                const cx = 74 + i * 9;
                return <circle key={i} cx={cx} cy="34" r="3" fill={ledFill} />;
              })}
            </g>

            {/* Lampu DRS mini */}
            <rect x="92" y="42" width="36" height="12" rx="3" fill={drsColor} />
            <text
              x="110"
              y="50.5"
              textAnchor="middle"
              fontSize="7.5"
              fontWeight="800"
              fill={drsTextColor}
              fontFamily="Inter, system-ui, sans-serif"
            >
              DRS
            </text>

            {/* Layar tengah + Gear */}
            <rect
              x="76"
              y="59"
              width="68"
              height="52"
              rx="6"
              fill="#090d14"
              stroke="#2b364d"
              strokeWidth="1.5"
            />
            <text
              x="110"
              y="95"
              textAnchor="middle"
              fontSize="30"
              fontWeight="800"
              fill="#e6edf7"
              fontFamily="Inter, system-ui, sans-serif"
            >
              {formatGear(gear)}
            </text>

            {/* Tombol & dial dekoratif tanpa logo tim */}
            <circle cx="67" cy="48" r="4.5" fill="#ef4444" />
            <circle cx="153" cy="48" r="4.5" fill="#38bdf8" />
            <circle cx="66" cy="118" r="5" fill="#eab308" />
            <circle cx="154" cy="118" r="5" fill="#22c55e" />
            <circle cx="88" cy="128" r="6" fill="#1e293b" stroke="#475569" strokeWidth="1.5" />
            <circle cx="110" cy="128" r="6" fill="#1e293b" stroke="#475569" strokeWidth="1.5" />
            <circle cx="132" cy="128" r="6" fill="#1e293b" stroke="#475569" strokeWidth="1.5" />
          </svg>
        </div>
      </div>

      <div className={`steering-angle ${isWarning ? "steering-angle-warn" : ""}`}>
        {formatSteerAngle(angleDeg)}
      </div>
    </div>
  );
}
