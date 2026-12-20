'use client';

import { useEffect, useState } from 'react';

const STARS = [
  { left: '7%', top: '9%', size: 1.6, delay: '0s' },
  { left: '14%', top: '18%', size: 2.1, delay: '-1.3s' },
  { left: '22%', top: '6%', size: 1.4, delay: '-2.7s' },
  { left: '31%', top: '14%', size: 2.4, delay: '-0.5s' },
  { left: '40%', top: '8%', size: 1.5, delay: '-3.4s' },
  { left: '49%', top: '19%', size: 1.9, delay: '-1.8s' },
  { left: '57%', top: '7%', size: 1.4, delay: '-2.2s' },
  { left: '64%', top: '15%', size: 2.3, delay: '-0.9s' },
  { left: '73%', top: '6%', size: 1.6, delay: '-3.0s' },
  { left: '81%', top: '17%', size: 2.0, delay: '-1.1s' },
  { left: '88%', top: '9%', size: 1.5, delay: '-2.5s' },
  { left: '94%', top: '21%', size: 1.8, delay: '-0.3s' },
  { left: '19%', top: '26%', size: 1.3, delay: '-2.0s' },
  { left: '45%', top: '27%', size: 1.4, delay: '-0.7s' },
  { left: '69%', top: '25%', size: 1.5, delay: '-3.2s' },
  { left: '84%', top: '28%', size: 1.3, delay: '-1.6s' },
];

const RAIN_DROPS = Array.from({ length: 42 }, (_, i) => ({
  left: `${(i * 2.45 + (i % 7) * 0.9) % 100}%`,
  delay: `${-((i * 0.29) % 2.1).toFixed(2)}s`,
  duration: `${(0.68 + (i % 5) * 0.11).toFixed(2)}s`,
  length: 16 + (i % 4) * 7,
  opacity: (0.28 + (i % 4) * 0.12).toFixed(2),
}));

const MOTES = [
  { left: '11%', top: '62%', size: 3, delay: '0s', duration: '22s', drift: '24px' },
  { left: '27%', top: '48%', size: 2.5, delay: '-6s', duration: '26s', drift: '-18px' },
  { left: '43%', top: '68%', size: 3.5, delay: '-12s', duration: '24s', drift: '20px' },
  { left: '61%', top: '42%', size: 2.5, delay: '-3s', duration: '28s', drift: '-22px' },
  { left: '77%', top: '56%', size: 3, delay: '-9s', duration: '21s', drift: '16px' },
  { left: '89%', top: '38%', size: 3.5, delay: '-15s', duration: '25s', drift: '-24px' },
];

export function resolveSkyPhase(mode = 'auto', date = new Date()) {
  if (['morning', 'day', 'sunset', 'night'].includes(mode)) return mode;
  const hour = date.getHours();
  if (hour >= 5 && hour < 11) return 'morning';
  if (hour >= 11 && hour < 17) return 'day';
  if (hour >= 17 && hour < 20) return 'sunset';
  return 'night';
}

function RealisticCloud({ className, variant = 1 }) {
  if (variant === 2) {
    return (
      <svg className={`cloud-svg ${className}`} viewBox="0 0 320 96" focusable="false">
        <defs>
          <linearGradient id="sf-cloud-g2" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" className="cloud-stop-top" />
            <stop offset="68%" className="cloud-stop-mid" />
            <stop offset="100%" className="cloud-stop-bot" />
          </linearGradient>
        </defs>
        <path
          fill="url(#sf-cloud-g2)"
          d="M28,74 C12,74 4,65 10,55 C14,47 26,45 36,48 C40,34 58,24 78,28 C88,12 116,6 138,16 C152,6 178,6 196,18 C212,14 232,22 238,36 C256,34 274,40 278,52 C294,50 308,56 306,66 C304,74 288,76 266,76 L46,76 C36,76 32,74 28,74 Z"
        />
      </svg>
    );
  }
  return (
    <svg className={`cloud-svg ${className}`} viewBox="0 0 280 86" focusable="false">
      <defs>
        <linearGradient id="sf-cloud-g1" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" className="cloud-stop-top" />
          <stop offset="65%" className="cloud-stop-mid" />
          <stop offset="100%" className="cloud-stop-bot" />
        </linearGradient>
      </defs>
      <path
        fill="url(#sf-cloud-g1)"
        d="M24,68 C10,68 4,58 12,48 C18,40 30,38 42,42 C48,26 68,16 90,22 C104,6 136,2 158,16 C174,8 198,12 208,28 C226,26 244,34 248,48 C262,48 272,56 268,64 C264,70 248,70 226,70 L40,70 C32,70 28,68 24,68 Z"
      />
    </svg>
  );
}

function Seagull({ className }) {
  return (
    <svg className={`seagull ${className}`} viewBox="0 0 60 28" focusable="false">
      <path className="wing-left" d="M30 16 C22 7 12 6 3 13 C11 10 20 12 28 18 Z" />
      <path className="wing-right" d="M30 16 C38 7 48 6 57 13 C49 10 40 12 32 18 Z" />
      <ellipse cx="30" cy="17.2" rx="3.4" ry="1.4" className="bird-body" />
    </svg>
  );
}

export default function SummerBackdrop({
  showSky = true,
  beachSand = true,
  vessels = true,
  dayNightMode = 'auto',
  rainMode = 'sometimes',
  cloudsBirds = true,
}) {
  const [clockPhase, setClockPhase] = useState('day');

  useEffect(() => {
    const update = () => setClockPhase(resolveSkyPhase('auto', new Date()));
    update();
    const timer = window.setInterval(update, 60_000);
    return () => window.clearInterval(timer);
  }, []);

  const skyPhase = dayNightMode === 'auto' ? clockPhase : resolveSkyPhase(dayNightMode);
  const isNight = skyPhase === 'night';
  const showAnything = showSky || beachSand || vessels || cloudsBirds || rainMode !== 'off';
  if (!showAnything) return null;

  return (
    <div className={`summer-backdrop sky-${skyPhase}`} aria-hidden="true">
      {showSky && (
        <>
          <div className="summer-sky-wash" />
          <div className="summer-sun-glow" />
          {!isNight && <div className="summer-sunbeams" />}
          <div className="summer-horizon-wash" />

          {!isNight ? (
            <div className={`celestial-body celestial-sun sun-${skyPhase}`}>
              <span className="sun-halo" />
              <span className="sun-core" />
            </div>
          ) : (
            <div className="celestial-body celestial-moon">
              <span className="moon-halo" />
              <svg viewBox="0 0 80 80" width="60" height="60" focusable="false">
                <defs>
                  <radialGradient id="sf-moon-grad" cx="34%" cy="32%" r="68%">
                    <stop offset="0%" stopColor="#fffef5" />
                    <stop offset="52%" stopColor="#eaeff6" />
                    <stop offset="85%" stopColor="#c4d0df" />
                    <stop offset="100%" stopColor="#9fb0c6" />
                  </radialGradient>
                </defs>
                <circle cx="40" cy="40" r="28" fill="url(#sf-moon-grad)" />
                <circle cx="29" cy="30" r="5" fill="#b9c6d6" opacity="0.48" />
                <circle cx="49" cy="47" r="6.5" fill="#aebccb" opacity="0.4" />
                <circle cx="47" cy="27" r="3.2" fill="#bcc8d6" opacity="0.42" />
                <circle cx="34" cy="50" r="3.8" fill="#b4c2d1" opacity="0.35" />
                <circle cx="26" cy="41" r="2.2" fill="#bcc8d6" opacity="0.38" />
              </svg>
            </div>
          )}

          {!isNight && (
            <div className="summer-motes">
              {MOTES.map((mote, index) => (
                <span
                  key={index}
                  className="summer-mote"
                  style={{
                    left: mote.left,
                    top: mote.top,
                    width: `${mote.size}px`,
                    height: `${mote.size}px`,
                    animationDelay: mote.delay,
                    animationDuration: mote.duration,
                    '--mote-drift': mote.drift,
                  }}
                />
              ))}
            </div>
          )}
        </>
      )}

      {/* Atmospheric Layer: Stars (Night), Realistic Volumetric Clouds & Flapping Seagulls */}
      {cloudsBirds && (
        <div className="atmosphere-layer">
          {isNight && (
            <div className="night-stars">
              {STARS.map((star, index) => (
                <span
                  key={index}
                  className="night-star"
                  style={{
                    left: star.left,
                    top: star.top,
                    width: `${star.size}px`,
                    height: `${star.size}px`,
                    animationDelay: star.delay,
                  }}
                />
              ))}
            </div>
          )}

          <RealisticCloud className="cloud-a" variant={1} />
          <RealisticCloud className="cloud-b" variant={2} />
          <RealisticCloud className="cloud-c" variant={1} />

          {!isNight && (
            <div className="seagulls">
              <Seagull className="seagull-1" />
              <Seagull className="seagull-2" />
              <Seagull className="seagull-3" />
              <Seagull className="seagull-4" />
            </div>
          )}
        </div>
      )}

      {/* Unified Coastal Ocean Scene: Horizon Sea, Vessels Seated ON Waterline, Waves, Lighthouse, Sand */}
      {(beachSand || vessels) && (
        <div className="coastal-scene">
          {/* Far Horizon Ocean Band + Sun/Moon Shimmer Reflection */}
          <div className="ocean-horizon-band">
            <div className="water-shimmer" />
          </div>

          {/* Back Ocean Swell (behind ships) */}
          <svg
            className="beach-wave-svg ocean-swell-far"
            viewBox="0 0 1440 120"
            preserveAspectRatio="none"
            focusable="false"
          >
            <path d="M0,46 C260,30 520,60 820,42 C1100,26 1280,54 1440,40 L1440,120 L0,120 Z" />
          </svg>

          {/* Realistic Vessels — seated right INSIDE the waterline with soft reflections & wakes */}
          {vessels && (
            <div className="ocean-vessels">
              {/* 1. Distant Headland Cliff + Tapered Coastal Lighthouse */}
              <div className="coastal-lighthouse">
                <div className={`lighthouse-beam${isNight || skyPhase === 'sunset' ? ' is-lit' : ''}`} />
                <svg viewBox="0 0 96 96" width="84" height="84" focusable="false">
                  <defs>
                    <linearGradient id="sf-lh-wall" x1="0" y1="0" x2="1" y2="0">
                      <stop offset="0%" stopColor="#d2dde4" />
                      <stop offset="48%" stopColor="#f4f8fa" />
                      <stop offset="100%" stopColor="#8fa1ae" />
                    </linearGradient>
                    <linearGradient id="sf-cliff" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#26323d" />
                      <stop offset="100%" stopColor="#101820" />
                    </linearGradient>
                  </defs>
                  {/* Rocky headland */}
                  <path fill="url(#sf-cliff)" d="M12,96 L24,78 L42,72 L70,68 L96,74 L96,96 Z" />
                  {/* Tapered lighthouse masonry */}
                  <path fill="url(#sf-lh-wall)" d="M55,22 L66,22 L71,72 L50,72 Z" />
                  <path fill="#b84a40" opacity="0.88" d="M54,34 L67,34 L68,41 L53,41 Z" />
                  <path fill="#b84a40" opacity="0.88" d="M52,50 L69,50 L70,57 L51,57 Z" />
                  {/* Gallery railing */}
                  <rect x="51" y="20" width="19" height="2.6" rx="1" fill="#2c3c48" />
                  {/* Lantern room & cupola */}
                  <rect x="55" y="12" width="11" height="8" rx="0.8" fill="#1e2d39" />
                  <line x1="58.5" y1="12" x2="58.5" y2="20" stroke="#7d90a0" strokeWidth="0.8" />
                  <line x1="62.5" y1="12" x2="62.5" y2="20" stroke="#7d90a0" strokeWidth="0.8" />
                  <path d="M53.5,12 Q60.5,3 67.5,12 Z" fill="#9a3a32" />
                  <circle cx="60.5" cy="16" r="2.6" className={isNight || skyPhase === 'sunset' ? 'lh-lamp-on' : 'lh-lamp-off'} />
                </svg>
              </div>

              {/* 2. Modern Luxury Cruise Liner (far lane, glides slowly left -> right) */}
              <div className="vessel cruise-ship">
                <svg viewBox="0 0 280 96" width="236" height="81" focusable="false">
                  <defs>
                    <linearGradient id="sf-cruise-hull" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#1e3144" />
                      <stop offset="68%" stopColor="#111e2b" />
                      <stop offset="100%" stopColor="#0a131c" />
                    </linearGradient>
                    <linearGradient id="sf-cruise-super" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#f3f7fa" />
                      <stop offset="100%" stopColor="#bccbd6" />
                    </linearGradient>
                  </defs>
                  {/* Soft trailing smoke wisps */}
                  <ellipse cx="118" cy="14" rx="8" ry="3.2" className="ship-smoke smoke-1" />
                  <ellipse cx="102" cy="11" rx="11" ry="3.8" className="ship-smoke smoke-2" />
                  <ellipse cx="82" cy="9" rx="13" ry="4" className="ship-smoke smoke-3" />
                  {/* Radar mast & satellite domes */}
                  <line x1="176" y1="16" x2="176" y2="30" stroke="#9db0c0" strokeWidth="1.2" />
                  <line x1="170" y1="21" x2="182" y2="21" stroke="#9db0c0" strokeWidth="1" />
                  <circle cx="152" cy="24" r="3" fill="#e6eef3" />
                  <circle cx="160" cy="25" r="2.2" fill="#e6eef3" />
                  {/* Sculpted twin funnels */}
                  <path d="M116,18 L134,18 L139,34 L119,34 Z" fill="#233749" />
                  <path d="M117,22 L135,22 L136,26 L118,26 Z" fill="#5bd1b7" opacity="0.85" />
                  <path d="M140,26 L149,26 L151,34 L141,34 Z" fill="#2d4356" />
                  {/* Tiered balcony decks */}
                  <path fill="url(#sf-cruise-super)" d="M74,32 L176,32 L182,39 L68,39 Z" />
                  <path fill="url(#sf-cruise-super)" d="M52,39 L196,39 L204,47 L44,47 Z" />
                  <path fill="url(#sf-cruise-super)" d="M36,47 L214,47 L224,56 L26,56 Z" />
                  {/* Bridge visor */}
                  <path fill="#1b2e40" d="M192,40 L204,40 L209,46 L193,46 Z" />
                  {/* Dark balcony shadow strips */}
                  <line x1="72" y1="35.5" x2="176" y2="35.5" stroke="#364f66" strokeWidth="1.2" opacity="0.65" />
                  <line x1="48" y1="43" x2="191" y2="43" stroke="#364f66" strokeWidth="1.4" opacity="0.65" />
                  <line x1="32" y1="51" x2="216" y2="51" stroke="#364f66" strokeWidth="1.6" opacity="0.65" />
                  {/* Lifeboats along promenade */}
                  {[86, 102, 118, 134, 150].map((x) => (
                    <rect key={`lb-${x}`} x={x} y="53.5" width="11" height="3.2" rx="1.6" fill="#e6924e" opacity="0.88" />
                  ))}
                  {/* Sleek flared hull */}
                  <path fill="url(#sf-cruise-hull)" d="M12,56 L266,56 C258,64 248,70 236,74 L26,74 C16,70 12,63 12,56 Z" />
                  <line x1="16" y1="68" x2="246" y2="68" stroke="#8a3d38" strokeWidth="2.2" opacity="0.72" />
                  <line x1="13" y1="58" x2="263" y2="58" stroke="#7adfc8" strokeWidth="0.9" opacity="0.5" />
                  {/* Lit cabin portholes & windows */}
                  {[42, 54, 66, 78, 90, 102, 114, 126, 138, 150, 162, 174, 186, 198].map((x) => (
                    <rect key={`cw1-${x}`} x={x} y="48.5" width="4.5" height="2.4" rx="0.5" className="ship-window" />
                  ))}
                  {[58, 70, 82, 94, 106, 118, 130, 142, 154, 166, 178].map((x) => (
                    <rect key={`cw2-${x}`} x={x} y="41" width="4.2" height="2.2" rx="0.5" className="ship-window" />
                  ))}
                  {[36, 48, 60, 72, 190, 202, 214, 226].map((x) => (
                    <circle key={`ph-${x}`} cx={x} cy="62" r="1.2" className="ship-window" />
                  ))}
                  {/* Subtle water wake & reflection */}
                  <ellipse cx="132" cy="75" rx="126" ry="3.2" className="water-wake" />
                  <path d="M12,74 L236,74 L222,82 L26,82 Z" fill="rgba(16, 30, 44, 0.35)" />
                </svg>
              </div>

              {/* 3. Classic Billowing Sailboat (mid lane, glides right -> left, well-spaced!) */}
              <div className="vessel sailboat">
                <svg viewBox="0 0 110 92" width="84" height="70" focusable="false">
                  <defs>
                    <linearGradient id="sf-sail-main" x1="0" y1="0" x2="1" y2="0.8">
                      <stop offset="0%" stopColor="#ffffff" />
                      <stop offset="58%" stopColor="#e5eef4" />
                      <stop offset="100%" stopColor="#b2c5d3" />
                    </linearGradient>
                    <linearGradient id="sf-sail-jib" x1="0" y1="0" x2="1" y2="1">
                      <stop offset="0%" stopColor="#f5f9fc" />
                      <stop offset="100%" stopColor="#a7bccb" />
                    </linearGradient>
                    <linearGradient id="sf-yacht-hull" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#2c4459" />
                      <stop offset="100%" stopColor="#14212e" />
                    </linearGradient>
                  </defs>
                  {/* Rigging stays */}
                  <line x1="56" y1="8" x2="16" y2="63" stroke="rgba(190,210,224,0.45)" strokeWidth="0.7" />
                  <line x1="56" y1="8" x2="95" y2="62" stroke="rgba(190,210,224,0.45)" strokeWidth="0.7" />
                  {/* Billowing curved mainsail (sailing left!) */}
                  <path fill="url(#sf-sail-main)" d="M56,10 C68,26 78,42 87,59 Q70,56 56,59 Z" />
                  {/* Billowing curved foresail/jib */}
                  <path fill="url(#sf-sail-jib)" d="M53,15 C39,31 28,46 19,61 Q36,56 53,58 Z" />
                  {/* Mast & boom */}
                  <line x1="55" y1="7" x2="55" y2="63" stroke="#d0dde6" strokeWidth="1.8" />
                  <line x1="55" y1="59" x2="88" y2="59" stroke="#b0c2cf" strokeWidth="1.4" />
                  {/* Deck cabin */}
                  <path fill="#eef4f8" d="M40,60 L72,60 L78,64 L36,64 Z" />
                  {/* Sleek yacht hull */}
                  <path fill="url(#sf-yacht-hull)" d="M12,62 C26,64 78,64 98,61 L88,73 L24,73 C18,70 14,66 12,62 Z" />
                  <line x1="16" y1="65.5" x2="94" y2="65" stroke="#d8a866" strokeWidth="1.2" opacity="0.82" />
                  {/* Subtle water wake & masthead lantern at night */}
                  <ellipse cx="56" cy="74" rx="46" ry="2.6" className="water-wake" />
                  {isNight && <circle cx="55" cy="7" r="2.1" className="sail-lantern" />}
                </svg>
              </div>

              {/* 4. Small Coastal Cabin Trawler (foreground lane, staggered far away) */}
              <div className="vessel small-boat">
                <svg viewBox="0 0 96 60" width="70" height="44" focusable="false">
                  <defs>
                    <linearGradient id="sf-trawler-hull" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#3c5a70" />
                      <stop offset="100%" stopColor="#1b2c39" />
                    </linearGradient>
                  </defs>
                  {/* Antenna mast */}
                  <line x1="42" y1="9" x2="42" y2="24" stroke="#9db2c2" strokeWidth="1.1" />
                  <line x1="38" y1="14" x2="46" y2="14" stroke="#9db2c2" strokeWidth="0.9" />
                  {/* Wheelhouse */}
                  <path fill="#e7eff4" d="M32,22 L51,22 L56,34 L30,34 Z" />
                  <path fill="#1e3142" d="M36,24.5 L49.5,24.5 L52,30 L35.5,30 Z" />
                  {/* Raked cabin hull */}
                  <path fill="url(#sf-trawler-hull)" d="M12,34 L82,33 L73,45 L20,45 C16,42 13,38 12,34 Z" />
                  <line x1="15" y1="36.5" x2="79" y2="36" stroke="#c86852" strokeWidth="1.4" opacity="0.85" />
                  {/* Wake */}
                  <ellipse cx="46" cy="46" rx="36" ry="2.2" className="water-wake" />
                  {isNight && <circle cx="42" cy="9" r="1.9" className="sail-lantern" />}
                </svg>
              </div>
            </div>
          )}

          {/* Mid & Front Shoreline Waves (sit IN FRONT of vessel bottoms so hulls look submerged!) */}
          <svg
            className="beach-wave-svg beach-wave-back"
            viewBox="0 0 1440 120"
            preserveAspectRatio="none"
            focusable="false"
          >
            <path d="M0,58 C240,34 480,76 760,52 C1040,28 1260,68 1440,48 L1440,120 L0,120 Z" />
          </svg>
          <svg
            className="beach-wave-svg beach-wave-front"
            viewBox="0 0 1440 120"
            preserveAspectRatio="none"
            focusable="false"
          >
            <path d="M0,66 C260,88 520,42 780,64 C1060,86 1260,44 1440,62 L1440,120 L0,120 Z" />
            <path
              className="beach-foam-crest"
              d="M0,66 C260,88 520,42 780,64 C1060,86 1260,44 1440,62"
              fill="none"
              strokeWidth="2.2"
              strokeLinecap="round"
            />
          </svg>

          {/* Bottom Beach Sand Dunes */}
          {beachSand && (
            <div className="summer-beach">
              <svg
                className="beach-sand-svg"
                viewBox="0 0 1440 110"
                preserveAspectRatio="none"
                focusable="false"
              >
                <defs>
                  <linearGradient id="sf-sand-back" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" className="sand-stop-back-top" />
                    <stop offset="100%" className="sand-stop-back-bot" />
                  </linearGradient>
                  <linearGradient id="sf-sand-front" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" className="sand-stop-front-top" />
                    <stop offset="100%" className="sand-stop-front-bot" />
                  </linearGradient>
                </defs>
                <path
                  fill="url(#sf-sand-back)"
                  d="M0,58 C280,30 540,76 860,48 C1120,26 1300,60 1440,48 L1440,110 L0,110 Z"
                />
                <path
                  fill="url(#sf-sand-front)"
                  d="M0,76 C310,54 610,92 940,68 C1180,52 1340,76 1440,66 L1440,110 L0,110 Z"
                />
                <circle cx="195" cy="94" r="2.1" className="sand-grain" />
                <circle cx="428" cy="88" r="1.7" className="sand-grain" />
                <circle cx="670" cy="96" r="2.3" className="sand-grain" />
                <circle cx="892" cy="86" r="1.8" className="sand-grain" />
                <circle cx="1125" cy="92" r="2.1" className="sand-grain" />
                <circle cx="1310" cy="89" r="1.6" className="sand-grain" />
                <ellipse cx="320" cy="97" rx="18" ry="1.6" className="sand-ripple" />
                <ellipse cx="780" cy="98" rx="22" ry="1.8" className="sand-ripple" />
                <ellipse cx="1210" cy="96" rx="16" ry="1.5" className="sand-ripple" />
              </svg>
              <div className="beach-sand-grain-overlay" />
            </div>
          )}
        </div>
      )}

      {/* Rain Layer (sometimes / on / off) */}
      {rainMode !== 'off' && (
        <div className={`rain-layer${rainMode === 'sometimes' ? ' rain-sometimes' : ' rain-always'}`}>
          {RAIN_DROPS.map((drop, index) => (
            <span
              key={index}
              className="raindrop"
              style={{
                left: drop.left,
                height: `${drop.length}px`,
                opacity: drop.opacity,
                animationDelay: drop.delay,
                animationDuration: drop.duration,
              }}
            />
          ))}
        </div>
      )}
    </div>
  );
}
