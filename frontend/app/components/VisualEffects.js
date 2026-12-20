'use client';

import { useEffect, useMemo, useRef, useState } from 'react';

const loaderAnimation = {
  v: '5.7.4',
  fr: 60,
  ip: 0,
  op: 60,
  w: 48,
  h: 48,
  nm: 'Sentinel scan indicator',
  ddd: 0,
  assets: [],
  layers: [{
    ddd: 0,
    ind: 1,
    ty: 4,
    nm: 'Orbit',
    sr: 1,
    ks: {
      o: { a: 0, k: 100 },
      r: { a: 1, k: [
        { t: 0, s: [0], e: [360], o: { x: 0.167, y: 0.167 }, i: { x: 0.833, y: 0.833 } },
        { t: 60, s: [360] },
      ] },
      p: { a: 0, k: [24, 24, 0] },
      a: { a: 0, k: [0, 0, 0] },
      s: { a: 0, k: [100, 100, 100] },
    },
    ao: 0,
    shapes: [
      { ty: 'el', p: { a: 0, k: [0, 0] }, s: { a: 0, k: [28, 28] }, nm: 'Ring' },
      { ty: 'st', c: { a: 0, k: [0.33, 0.82, 0.7, 1] }, o: { a: 0, k: 100 }, w: { a: 0, k: 3 }, lc: 2, lj: 2, nm: 'Stroke' },
      { ty: 'tm', s: { a: 0, k: 0 }, e: { a: 0, k: 76 }, o: { a: 0, k: 0 }, m: 1, nm: 'Arc' },
      { ty: 'tr', p: { a: 0, k: [0, 0] }, a: { a: 0, k: [0, 0] }, s: { a: 0, k: [100, 100] }, r: { a: 0, k: 0 }, o: { a: 0, k: 100 }, sk: { a: 0, k: 0 }, sa: { a: 0, k: 0 } },
    ],
  }],
  markers: [],
};

function prefersReducedMotion() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

function allowWebGL() {
  return !prefersReducedMotion()
    && !window.matchMedia('(max-width: 760px), (pointer: coarse)').matches
    && !navigator.connection?.saveData
    && (navigator.hardwareConcurrency || 4) > 2;
}

export function LottieLoader({ label = 'Loading' }) {
  const host = useRef(null);

  useEffect(() => {
    let cancelled = false;
    let animation;
    import('lottie-web')
      .then((module) => {
        if (cancelled || !host.current) return;
        const lottie = module.default || module;
        animation = lottie.loadAnimation({
          container: host.current,
          renderer: 'svg',
          loop: true,
          autoplay: !prefersReducedMotion(),
          animationData: loaderAnimation,
        });
      })
      .catch((error) => console.warn('Lottie loading indicator could not initialize.', error));

    return () => {
      cancelled = true;
      animation?.destroy();
    };
  }, []);

  return <span ref={host} className="lottie-loader" role="img" aria-label={label} />;
}

export function ScanProgress() {
  const sweep = useRef(null);

  useEffect(() => {
    let cancelled = false;
    let tween;
    if (prefersReducedMotion()) return undefined;
    import('gsap')
      .then(({ gsap }) => {
        if (!cancelled && sweep.current) {
          tween = gsap.fromTo(sweep.current, { xPercent: -120 }, {
            xPercent: 420,
            duration: 1.65,
            ease: 'sine.inOut',
            repeat: -1,
          });
        }
      })
      .catch((error) => console.warn('GSAP scan indicator could not initialize.', error));

    return () => {
      cancelled = true;
      tween?.kill();
    };
  }, []);

  return (
    <div className="scan-progress" role="progressbar" aria-label="Advisory checks in progress" aria-valuetext="Waiting for live advisory checks">
      <span ref={sweep} />
    </div>
  );
}

export function AnimatedValue({ value }) {
  const target = useRef(null);

  useEffect(() => {
    if (prefersReducedMotion() || !target.current) return undefined;
    let cancelled = false;
    let animation;
    import('animejs')
      .then(({ animate }) => {
        if (!cancelled && target.current) {
          animation = animate(target.current, {
            scale: [0.96, 1],
            opacity: [0.62, 1],
            duration: 320,
            ease: 'outCubic',
          });
        }
      })
      .catch((error) => console.warn('Anime.js metric animation could not initialize.', error));
    return () => {
      cancelled = true;
      animation?.pause();
    };
  }, [value]);

  return <span ref={target}>{value}</span>;
}

export function SmoothScroll() {
  useEffect(() => {
    if (prefersReducedMotion() || window.matchMedia('(pointer: coarse)').matches) return undefined;
    let cancelled = false;
    let lenis;
    import('lenis')
      .then(({ default: Lenis }) => {
        if (!cancelled) lenis = new Lenis({ autoRaf: true, lerp: 0.12, smoothWheel: true, anchors: true, respectReducedMotion: true });
      })
      .catch((error) => console.warn('Lenis smooth scrolling could not initialize.', error));
    return () => {
      cancelled = true;
      lenis?.destroy();
    };
  }, []);

  return null;
}

export function OglBackdrop() {
  const host = useRef(null);

  useEffect(() => {
    if (!allowWebGL() || !host.current) return undefined;
    let cancelled = false;
    let frame = 0;
    let renderer;
    let resize;
    let canvas;

    import('ogl')
      .then(({ Renderer, Triangle, Program, Mesh }) => {
        if (cancelled || !host.current) return;
        renderer = new Renderer({ alpha: true, antialias: false, dpr: Math.min(window.devicePixelRatio || 1, 1.25) });
        const gl = renderer.gl;
        canvas = gl.canvas;
        canvas.setAttribute('aria-hidden', 'true');
        host.current.appendChild(canvas);
        const geometry = new Triangle(gl);
        const program = new Program(gl, {
          transparent: true,
          vertex: `
            attribute vec2 position;
            attribute vec2 uv;
            varying vec2 vUv;
            void main() {
              vUv = uv;
              gl_Position = vec4(position, 0.0, 1.0);
            }
          `,
          fragment: `
            precision highp float;
            uniform float uTime;
            uniform vec2 uResolution;
            varying vec2 vUv;
            void main() {
              vec2 uv = vUv;
              vec2 p = (uv - 0.5) * vec2(uResolution.x / max(uResolution.y, 1.0), 1.0);
              float wave = abs(p.x - 0.20 * sin(uv.y * 5.0 + uTime * 0.14));
              float filament = exp(-wave * 10.0) * (0.25 + 0.75 * sin(uv.y * 4.0 + uTime * 0.2) * sin(uv.y * 4.0 + uTime * 0.2));
              float halo = exp(-length(p * vec2(0.7, 1.2)) * 2.8);
              vec3 color = mix(vec3(0.015, 0.08, 0.10), vec3(0.12, 0.72, 0.58), clamp(filament + halo * 0.18, 0.0, 1.0));
              float alpha = min(0.52, filament * 0.28 + halo * 0.16);
              gl_FragColor = vec4(color, alpha);
            }
          `,
          uniforms: { uTime: { value: 0 }, uResolution: { value: [1, 1] } },
        });
        const mesh = new Mesh(gl, { geometry, program });
        resize = () => {
          const bounds = host.current?.getBoundingClientRect();
          if (!bounds) return;
          renderer.setSize(bounds.width, bounds.height);
          program.uniforms.uResolution.value = [bounds.width, bounds.height];
        };
        resize();
        window.addEventListener('resize', resize);

        let lastFrame = 0;
        const draw = (time) => {
          if (cancelled) return;
          if (time - lastFrame > 45) {
            lastFrame = time;
            program.uniforms.uTime.value = time * 0.001;
            renderer.render({ scene: mesh });
          }
          frame = window.requestAnimationFrame(draw);
        };
        frame = window.requestAnimationFrame(draw);
      })
      .catch((error) => console.warn('OGL ambient background could not initialize.', error));

    return () => {
      cancelled = true;
      window.cancelAnimationFrame(frame);
      if (resize) window.removeEventListener('resize', resize);
      canvas?.remove();
      renderer?.gl.getExtension('WEBGL_lose_context')?.loseContext();
    };
  }, []);

  return <div ref={host} className="ogl-backdrop" aria-hidden="true" />;
}

export function ThreeSignalOrbit() {
  const host = useRef(null);

  useEffect(() => {
    if (!allowWebGL() || !host.current) return undefined;
    let cancelled = false;
    let frame = 0;
    let renderer;
    let scene;
    let camera;
    let orbit;
    let points;
    let resizeObserver;

    import('three')
      .then((THREE) => {
        if (cancelled || !host.current) return;
        const hostElement = host.current;
        scene = new THREE.Scene();
        camera = new THREE.PerspectiveCamera(42, 1, 0.1, 10);
        camera.position.z = 3.2;
        renderer = new THREE.WebGLRenderer({ alpha: true, antialias: false, powerPreference: 'low-power' });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.25));
        renderer.setClearColor(0x000000, 0);
        hostElement.appendChild(renderer.domElement);

        orbit = new THREE.Mesh(
          new THREE.IcosahedronGeometry(0.92, 1),
          new THREE.MeshBasicMaterial({ color: 0x5bd9b7, wireframe: true, transparent: true, opacity: 0.19 }),
        );
        scene.add(orbit);

        const positions = [];
        for (let index = 0; index < 36; index += 1) {
          const y = 1 - (index / 35) * 2;
          const radius = Math.sqrt(1 - y * y);
          const angle = index * 2.399963;
          positions.push(Math.cos(angle) * radius, y, Math.sin(angle) * radius);
        }
        const pointGeometry = new THREE.BufferGeometry();
        pointGeometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
        points = new THREE.Points(pointGeometry, new THREE.PointsMaterial({ color: 0x99f2d8, size: 0.028, transparent: true, opacity: 0.58 }));
        scene.add(points);

        const resize = () => {
          const bounds = hostElement.getBoundingClientRect();
          if (!bounds.width || !bounds.height) return;
          camera.aspect = bounds.width / bounds.height;
          camera.updateProjectionMatrix();
          renderer.setSize(bounds.width, bounds.height, false);
          renderer.render(scene, camera);
        };
        resizeObserver = new ResizeObserver(resize);
        resizeObserver.observe(hostElement);
        resize();

        let lastFrame = 0;
        const draw = (time) => {
          if (cancelled) return;
          if (time - lastFrame > 45) {
            lastFrame = time;
            orbit.rotation.y = time * 0.00008;
            orbit.rotation.x = Math.sin(time * 0.00012) * 0.14;
            points.rotation.y = -time * 0.00005;
            renderer.render(scene, camera);
          }
          frame = window.requestAnimationFrame(draw);
        };
        frame = window.requestAnimationFrame(draw);
      })
      .catch((error) => console.warn('Three.js ambient visual could not initialize.', error));

    return () => {
      cancelled = true;
      window.cancelAnimationFrame(frame);
      resizeObserver?.disconnect();
      if (scene) {
        scene.traverse((object) => {
          object.geometry?.dispose();
          if (Array.isArray(object.material)) object.material.forEach((material) => material.dispose());
          else object.material?.dispose();
        });
      }
      renderer?.dispose();
      renderer?.domElement.remove();
    };
  }, []);

  return <div ref={host} className="three-signal-orbit" aria-hidden="true" />;
}

function readThemeColors(element) {
  const fallback = {
    accent: '#7adfc8',
    amber: '#f0c66f',
    danger: '#ff9a9a',
    muted: '#8ea0b0',
    text: '#e9f1f5',
    surface: '#121922',
    line: '#2a3846',
  };
  if (!element || typeof window === 'undefined') return fallback;
  const styles = window.getComputedStyle(element);
  return {
    accent: styles.getPropertyValue('--accent').trim() || fallback.accent,
    amber: styles.getPropertyValue('--amber').trim() || fallback.amber,
    danger: styles.getPropertyValue('--danger').trim() || fallback.danger,
    muted: styles.getPropertyValue('--muted').trim() || fallback.muted,
    text: styles.getPropertyValue('--text').trim() || fallback.text,
    surface: styles.getPropertyValue('--surface').trim() || fallback.surface,
    line: styles.getPropertyValue('--line-strong').trim() || fallback.line,
  };
}

export function MatterFindingField({ findings, theme }) {
  const host = useRef(null);
  const [enabled, setEnabled] = useState(false);
  const entries = useMemo(() => findings.slice(0, 14), [findings]);

  useEffect(() => {
    if (!entries.length || !host.current || !allowWebGL()) return undefined;
    let cancelled = false;
    let frame = 0;
    let engine;
    let canvas;
    let mouseConstraint;
    let resizeObserver;
    let matter;

    import('matter-js')
      .then((module) => {
        if (cancelled || !host.current) return;
        matter = module.default || module;
        const { Engine, Bodies, Composite, Mouse, MouseConstraint } = matter;
        const container = host.current;
        const palette = readThemeColors(container);
        canvas = container.querySelector('canvas');
        const context = canvas?.getContext('2d');
        if (!canvas || !context) return;
        engine = Engine.create();
        engine.gravity.scale = 0;
        canvas.style.touchAction = 'none';

        const sizeCanvas = () => {
          const width = Math.max(320, container.clientWidth);
          const height = 220;
          const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
          canvas.width = Math.round(width * ratio);
          canvas.height = Math.round(height * ratio);
          canvas.style.height = `${height}px`;
          context.setTransform(ratio, 0, 0, ratio, 0, 0);
          Composite.clear(engine.world, false);
          const wall = 32;
          Composite.add(engine.world, [
            Bodies.rectangle(width / 2, -wall / 2, width, wall, { isStatic: true }),
            Bodies.rectangle(width / 2, height + wall / 2, width, wall, { isStatic: true }),
            Bodies.rectangle(-wall / 2, height / 2, wall, height, { isStatic: true }),
            Bodies.rectangle(width + wall / 2, height / 2, wall, height, { isStatic: true }),
          ]);
          const circles = entries.map(({ packageFinding }, index) => {
            const x = width * (index + 1) / (entries.length + 1);
            const y = height / 2 + Math.sin(index * 2.4) * 26;
            const body = Bodies.circle(x, y, 24, {
              restitution: 0.9,
              friction: 0,
              frictionAir: 0.012,
              label: packageFinding.name,
            });
            matter.Body.setVelocity(body, { x: Math.cos(index * 2.4) * 0.7, y: Math.sin(index * 2.4) * 0.55 });
            body.plugin.finding = packageFinding;
            return body;
          });
          Composite.add(engine.world, circles);
          return { width, height, ratio };
        };

        let bounds = sizeCanvas();
        if (!bounds) return;
        const mouse = Mouse.create(canvas);
        mouseConstraint = MouseConstraint.create(engine, {
          mouse,
          constraint: { stiffness: 0.16, render: { visible: false } },
        });
        Composite.add(engine.world, mouseConstraint);
        resizeObserver = new ResizeObserver(() => { bounds = sizeCanvas(); });
        resizeObserver.observe(container);
        setEnabled(true);

        let lastFrame = 0;
        const draw = (time) => {
          if (cancelled || !bounds) return;
          if (time - lastFrame > 32) {
            lastFrame = time;
            Engine.update(engine, 1000 / 30);
            context.clearRect(0, 0, bounds.width, bounds.height);
            engine.world.bodies.filter((body) => !body.isStatic).forEach((body) => {
              const packageFinding = body.plugin.finding;
              if (!packageFinding) return;
              const first = packageFinding.advisories?.[0];
              const color = first?.severity?.toLowerCase() === 'critical' ? palette.danger : palette.amber;
              context.beginPath();
              context.arc(body.position.x, body.position.y, 22, 0, Math.PI * 2);
              context.fillStyle = palette.surface;
              context.fill();
              context.strokeStyle = color;
              context.lineWidth = 1.6;
              context.stroke();
              context.fillStyle = palette.text;
              context.font = '600 9.5px ui-monospace, SFMono-Regular, Consolas, monospace';
              context.textAlign = 'center';
              context.textBaseline = 'middle';
              const label = packageFinding.name.length > 10 ? `${packageFinding.name.slice(0, 9)}…` : packageFinding.name;
              context.fillText(label, body.position.x, body.position.y, 38);
            });
          }
          frame = window.requestAnimationFrame(draw);
        };
        frame = window.requestAnimationFrame(draw);
      })
      .catch((error) => console.warn('Matter.js finding field could not initialize.', error));

    return () => {
      cancelled = true;
      window.cancelAnimationFrame(frame);
      resizeObserver?.disconnect();
      if (matter && engine) {
        if (mouseConstraint) matter.Composite.remove(engine.world, mouseConstraint);
        matter.Engine.clear(engine);
      }
      setEnabled(false);
    };
  }, [entries, theme]);

  if (!findings.length) return null;
  return (
    <section className="finding-field-panel" aria-label="Interactive vulnerability finding field">
      <div className="panel-heading"><div><small>INTERACTIVE VIEW</small><h2>Finding field</h2></div><span className="visual-hint">{enabled ? 'Drag a node to explore' : 'Static view available'}</span></div>
      <div ref={host} className={`matter-finding-field ${enabled ? 'is-active' : ''}`}>
        <canvas aria-hidden="true" />
        {!enabled && <div className="finding-field-fallback" aria-hidden="true">{entries.slice(0, 6).map(({ packageFinding }, index) => <span key={`${packageFinding.name}-${index}`}>{packageFinding.name}</span>)}</div>}
      </div>
      <p className="muted visual-caption">Each node represents a retained package finding; no dependency relationships are inferred.</p>
    </section>
  );
}

function localDayKey(date) {
  return `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
}

export function PixiCaseTimeline({ cases, theme }) {
  const host = useRef(null);
  const [ready, setReady] = useState(false);
  const data = useMemo(() => {
    const now = new Date();
    const days = Array.from({ length: 7 }, (_, index) => {
      const date = new Date(now);
      date.setDate(now.getDate() - (6 - index));
      return { key: localDayKey(date), label: date.toLocaleDateString(undefined, { weekday: 'short' }), count: 0 };
    });
    const counts = new Map(days.map((day) => [day.key, day]));
    cases.forEach((assessment) => {
      const day = counts.get(localDayKey(new Date(assessment.created * 1000)));
      if (day) day.count += 1;
    });
    return days;
  }, [cases]);

  useEffect(() => {
    if (!host.current || !cases.length
      || window.matchMedia('(max-width: 760px)').matches
      || navigator.connection?.saveData) return undefined;
    let cancelled = false;
    let observer;
    let app;
    let initialized = false;
    setReady(false);

    import('pixi.js')
      .then(async ({ Application, Graphics, Text }) => {
        if (cancelled || !host.current) return;
        const container = host.current;
        const instance = new Application();
        app = instance;
        await instance.init({
          backgroundAlpha: 0,
          antialias: true,
          autoDensity: true,
          resolution: Math.min(window.devicePixelRatio || 1, 1.5),
          resizeTo: container,
        });
        initialized = true;
        if (cancelled) {
          app = null;
          try { instance.destroy({ removeView: true }, { children: true }); } catch {}
          return;
        }
        instance.ticker.stop();
        instance.canvas.setAttribute('aria-hidden', 'true');
        container.appendChild(instance.canvas);
        setReady(true);

        const draw = () => {
          if (!app || cancelled) return;
          const palette = readThemeColors(container);
          const width = Math.max(280, container.clientWidth);
          const height = 176;
          const chartTop = 18;
          const chartBottom = 134;
          const max = Math.max(1, ...data.map((day) => day.count));
          app.stage.removeChildren().forEach((child) => child.destroy());
          const grid = new Graphics();
          [0, 0.5, 1].forEach((fraction) => {
            const y = chartBottom - fraction * (chartBottom - chartTop);
            grid.moveTo(32, y).lineTo(width - 12, y).stroke({ color: palette.muted, alpha: 0.22, width: 1 });
          });
          app.stage.addChild(grid);
          const plotWidth = width - 48;
          const slotWidth = plotWidth / data.length;
          data.forEach((day, index) => {
            const barWidth = Math.min(28, slotWidth * 0.42);
            const barHeight = day.count ? Math.max(6, (day.count / max) * 90) : 2;
            const x = 36 + index * slotWidth + (slotWidth - barWidth) / 2;
            const bar = new Graphics();
            bar.roundRect(x, chartBottom - barHeight, barWidth, barHeight, 5)
              .fill({ color: day.count ? palette.accent : palette.muted, alpha: day.count ? 0.92 : 0.3 });
            app.stage.addChild(bar);
            const label = new Text({
              text: day.label,
              style: { fill: palette.muted, fontSize: 10.5, fontFamily: 'ui-monospace, SFMono-Regular, Consolas, monospace' },
            });
            label.anchor.set(0.5, 0);
            label.x = x + barWidth / 2;
            label.y = 144;
            app.stage.addChild(label);
            if (day.count) {
              const value = new Text({
                text: String(day.count),
                style: { fill: palette.text, fontSize: 11, fontWeight: '600', fontFamily: 'ui-monospace, SFMono-Regular, Consolas, monospace' },
              });
              value.anchor.set(0.5, 1);
              value.x = x + barWidth / 2;
              value.y = chartBottom - barHeight - 6;
              app.stage.addChild(value);
            }
          });
          app.render();
        };

        draw();
        observer = new ResizeObserver(draw);
        observer.observe(container);
      })
      .catch((error) => console.warn('Pixi.js case timeline could not initialize.', error));

    return () => {
      cancelled = true;
      observer?.disconnect();
      const current = app;
      app = null;
      if (current && initialized) {
        try { current.destroy({ removeView: true }, { children: true }); } catch {}
      }
    };
  }, [cases, data, theme]);

  if (!cases.length) return null;
  return (
    <section className="timeline-panel" aria-label="Assessment cases over the last seven days">
      <div className="timeline-heading"><small>CASE ACTIVITY</small><span>LAST 7 DAYS</span></div>
      <figure className="timeline-chart">
        <div ref={host} className="pixi-case-timeline" aria-hidden="true" />
        {!ready && <div className="timeline-css-fallback" aria-hidden="true">
          {data.map((day) => <div key={day.key} className="timeline-day"><span style={{ height: `${Math.min(90, Math.max(2, day.count * 18))}px` }} /><small>{day.label}</small></div>)}
        </div>}
        <figcaption className="sr-only">Assessment cases by day for the last seven days: {data.map((day) => `${day.label} ${day.count}`).join(', ')}.</figcaption>
        <ol className="sr-only">{data.map((day) => <li key={day.key}>{day.label}: {day.count} assessment case(s)</li>)}</ol>
      </figure>
    </section>
  );
}
