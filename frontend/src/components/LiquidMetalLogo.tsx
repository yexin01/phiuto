"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { PhiutoMark, SOLID, MID, FAR } from "./PhiutoMark";
import { DEEP_SEAGLASS, SEAGLASS, AQUA_GREEN } from "@/lib/tokens";

interface LiquidMetalLogoProps {
  /** Size in pixels (width and height) */
  size?: number;
  /** Whether mouse interaction tilts and stirs the liquid */
  interactive?: boolean;
  /** Custom class name */
  className?: string;
  /** Show pixel condensation badge overlay */
  showBadge?: boolean;
  /** Show live interactive status pill */
  showControls?: boolean;
}

/**
 * 3D Liquid Metal Logo with Pixel Gathering Effect
 *
 * Simulates molten warm chrome over the Phiuto grid mark using native WebGL.
 * Features:
 * - Real-time signed distance elevation with fluid domain-warped wave dynamics
 * - Warm chrome metallic reflections tuned for cream (#FBFBF9) & dark seaglass (#1A5048)
 * - Chromatic refraction & dispersion along the fluid bevels
 * - Pixel grid micro-facets that preserve the brand's iconic digital pixel identity
 * - Interactive pointer tracking: 3D perspective tilt & surface fluid ripples
 * - Auto-settles under prefers-reduced-motion
 * - Auto-pauses offscreen via IntersectionObserver
 * - High-contrast SVG fallback if WebGL is unavailable
 */
export function LiquidMetalLogo({
  size = 460,
  interactive = true,
  className = "",
  showBadge = true,
  showControls = true,
}: LiquidMetalLogoProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [isHovered, setIsHovered] = useState(false);
  const [mode, setMode] = useState<"liquid" | "pixels" | "hybrid">("hybrid");
  const [motionReduced, setMotionReduced] = useState(false);
  const [webglSupported, setWebglSupported] = useState(true);
  const [tilt, setTilt] = useState({ x: 0, y: 0 });

  // Mouse uniform tracking
  const mouseRef = useRef({ x: 0.5, y: 0.5, targetX: 0.5, targetY: 0.5, speed: 0 });
  const rippleRef = useRef({ x: 0.5, y: 0.5, intensity: 0 });
  const animFrameRef = useRef<number | null>(null);
  const isVisibleRef = useRef(true);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setMotionReduced(mq.matches);
    const handler = (e: MediaQueryListEvent) => setMotionReduced(e.matches);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, []);

  const handlePointerMove = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (!interactive) return;
      const rect = e.currentTarget.getBoundingClientRect();
      const x = (e.clientX - rect.left) / rect.width;
      const y = 1.0 - (e.clientY - rect.top) / rect.height; // WebGL UV coordinates

      mouseRef.current.targetX = Math.max(0, Math.min(1, x));
      mouseRef.current.targetY = Math.max(0, Math.min(1, y));

      // 3D perspective tilt for container
      const tiltX = (x - 0.5) * 16;
      const tiltY = -(y - 0.5) * 16;
      setTilt({ x: tiltX, y: tiltY });
    },
    [interactive]
  );

  const handlePointerLeave = useCallback(() => {
    setIsHovered(false);
    mouseRef.current.targetX = 0.5;
    mouseRef.current.targetY = 0.5;
    setTilt({ x: 0, y: 0 });
  }, []);

  const handleClick = useCallback(
    (e: React.MouseEvent<HTMLDivElement>) => {
      if (!interactive) return;
      const rect = e.currentTarget.getBoundingClientRect();
      const x = (e.clientX - rect.left) / rect.width;
      const y = 1.0 - (e.clientY - rect.top) / rect.height;
      rippleRef.current = { x, y, intensity: 1.0 };
    },
    [interactive]
  );

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    // Offscreen rasterization of the Phiuto mark geometry for the SDF texture
    const texCanvas = document.createElement("canvas");
    const texSize = 512;
    texCanvas.width = texSize;
    texCanvas.height = texSize;
    const texCtx = texCanvas.getContext("2d", { willReadFrequently: true });

    if (texCtx) {
      texCtx.fillStyle = "#000000";
      texCtx.fillRect(0, 0, texSize, texSize);

      const scale = texSize / 120;
      // Draw solid cells (white: high elevation)
      texCtx.fillStyle = "#ffffff";
      for (const [x, y] of SOLID) {
        texCtx.fillRect(x * scale, y * scale, 6 * scale, 6 * scale);
      }

      // Draw mid scatter cells (light gray: 60% elevation)
      texCtx.fillStyle = "rgba(255, 255, 255, 0.65)";
      for (const [x, y] of MID) {
        texCtx.fillRect(x * scale, y * scale, 4 * scale, 4 * scale);
      }

      // Draw far scatter cells (dark gray: 35% elevation)
      texCtx.fillStyle = "rgba(255, 255, 255, 0.35)";
      for (const [x, y] of FAR) {
        texCtx.fillRect(x * scale, y * scale, 3 * scale, 3 * scale);
      }
    }

    // Initialize WebGL
    const gl =
      canvas.getContext("webgl2", { antialias: true, alpha: true, powerPreference: "high-performance" }) ||
      canvas.getContext("webgl", { antialias: true, alpha: true });

    if (!gl) {
      setWebglSupported(false);
      return;
    }

    // Fullscreen quad
    const vertices = new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]);
    const posBuffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, posBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);

    // Texture upload
    const logoTexture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, logoTexture);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, texCanvas);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

    // Shaders
    const vsSource = `
      attribute vec2 a_position;
      varying vec2 v_uv;
      void main() {
        v_uv = (a_position + 1.0) * 0.5;
        gl_Position = vec4(a_position, 0.0, 1.0);
      }
    `;

    const fsSource = `
      precision highp float;
      varying vec2 v_uv;

      uniform vec2 u_resolution;
      uniform float u_time;
      uniform vec2 u_mouse;
      uniform float u_ripple_intensity;
      uniform vec2 u_ripple_pos;
      uniform sampler2D u_logo_tex;
      uniform float u_mode; // 0.0 = liquid, 1.0 = pixels, 2.0 = hybrid
      uniform float u_reduced_motion;

      // Fractional Brownian Motion for fluid surface turbulence
      float hash(vec2 p) {
        return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
      }

      float noise(vec2 p) {
        vec2 i = floor(p);
        vec2 f = fract(p);
        vec2 u = f * f * (3.0 - 2.0 * f);
        return mix(mix(hash(i + vec2(0.0,0.0)), hash(i + vec2(1.0,0.0)), u.x),
                   mix(hash(i + vec2(0.0,1.0)), hash(i + vec2(1.0,1.0)), u.x), u.y);
      }

      float fbm(vec2 p) {
        float v = 0.0;
        float a = 0.5;
        vec2 shift = vec2(100.0);
        mat2 rot = mat2(cos(0.5), sin(0.5), -sin(0.5), cos(0.5));
        for (int i = 0; i < 4; ++i) {
          v += a * noise(p);
          p = rot * p * 2.0 + shift;
          a *= 0.5;
        }
        return v;
      }

      // Height function with fluid warping and pixel quantization
      float getHeight(vec2 uv) {
        // Zoom and center logo in canvas
        vec2 p = (uv - 0.5) * 1.35 + 0.5;
        if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0) return 0.0;

        float t = u_time * (u_reduced_motion > 0.5 ? 0.0 : 0.85);

        // Fluid wave domain distortion (liquid metal flow)
        float wave1 = sin(p.x * 9.0 + t * 1.6) * cos(p.y * 9.0 + t * 1.4);
        float wave2 = cos(p.x * 16.0 - t * 2.1) * sin(p.y * 16.0 + t * 1.8);
        vec2 fluidDistort = vec2(wave1, wave2) * 0.016;

        // Interactive mouse ripple disturbance
        float distToMouse = length(uv - u_mouse);
        float mouseWave = sin(distToMouse * 32.0 - t * 5.0) * exp(-distToMouse * 4.0) * 0.024;
        fluidDistort += normalize(uv - u_mouse + vec2(0.001)) * mouseWave;

        // Click ripple wave
        float distToRipple = length(uv - u_ripple_pos);
        float clickWave = sin(distToRipple * 40.0 - u_time * 8.0) * exp(-distToRipple * 5.0) * u_ripple_intensity * 0.05;
        fluidDistort += normalize(uv - u_ripple_pos + vec2(0.001)) * clickWave;

        // Apply distortion based on mode
        vec2 sampleUV = p;
        if (u_mode < 0.5) {
          // Pure liquid
          sampleUV += fluidDistort;
        } else if (u_mode > 1.5) {
          // Hybrid: soft liquid melt with pixel facets
          sampleUV += fluidDistort * 0.75;
        }

        vec4 tex = texture2D(u_logo_tex, sampleUV);
        float rawHeight = tex.r;

        // Add subtle pixel facet quantization if in hybrid or pixel mode
        if (u_mode > 0.5) {
          vec2 gridUV = floor(p * 28.0) / 28.0;
          float gridCell = texture2D(u_logo_tex, gridUV).r;
          float facet = (gridCell > 0.1) ? 0.08 * sin((p.x - gridUV.x) * 100.0) : 0.0;
          rawHeight += facet;
        }

        // Fluid noise ripples on top of metal surface
        if (rawHeight > 0.05 && u_reduced_motion < 0.5) {
          float surfaceTurbulence = fbm(p * 8.0 + t * 0.6) * 0.12;
          rawHeight += surfaceTurbulence * rawHeight;
        }

        return rawHeight;
      }

      void main() {
        vec2 uv = v_uv;
        float h = getHeight(uv);

        if (h < 0.02) {
          // Transparent outside the metallic emblem
          // Add subtle ambient floor shadow/glow
          vec2 center = uv - 0.5;
          float shadowDist = length(center);
          float glow = smoothstep(0.48, 0.1, shadowDist) * 0.04;
          gl_FragColor = vec4(0.10, 0.31, 0.28, glow); // Soft Seaglass ambient glow
          return;
        }

        // Calculate surface normal via finite differences
        float eps = 1.0 / u_resolution.x;
        float hL = getHeight(uv - vec2(eps, 0.0));
        float hR = getHeight(uv + vec2(eps, 0.0));
        float hD = getHeight(uv - vec2(0.0, eps));
        float hU = getHeight(uv + vec2(0.0, eps));

        // Normal vector
        vec3 N = normalize(vec3((hL - hR) * 3.8, (hD - hU) * 3.8, 1.0));
        vec3 V = normalize(vec3(0.0, 0.0, 1.0));
        vec3 R = reflect(-V, N);

        // Directional Studio Lights for Warm Chrome
        vec3 lightWarmKey = normalize(vec3(0.55, 0.75, 0.70));    // Key champagne light
        vec3 lightSeaglass = normalize(vec3(-0.65, -0.45, 0.60)); // Seaglass bounce fill
        vec3 lightRim = normalize(vec3(0.0, -0.9, -0.2));         // Subtle grazing rim

        // Interactive light tracking mouse
        vec3 lightMouse = normalize(vec3((u_mouse.x - 0.5) * 2.0, (u_mouse.y - 0.5) * 2.0, 0.8));

        // Specular highlights
        float specKey = pow(max(dot(R, lightWarmKey), 0.0), 38.0);
        float specMouse = pow(max(dot(R, lightMouse), 0.0), 48.0);
        float specBroad = pow(max(dot(R, lightWarmKey), 0.0), 8.0);
        float diffKey = max(dot(N, lightWarmKey), 0.0);

        // Fresnel reflection factor
        float F = 0.86 + 0.14 * pow(1.0 - max(dot(N, V), 0.0), 3.5);

        // Warm Chrome synthetic studio environment:
        // Sky: Warm Ivory/Cream (#FFF8EE)
        // Midtones: Warm Gold-Platinum Chrome (#E8DFC8 / #C9BC9F)
        // Horizon: Crisp Pale Mint (#A0D8CC)
        // Floor: Deep Seaglass (#1A5048)
        vec3 envCream = vec3(1.0, 0.97, 0.92);
        vec3 envWarmChrome = vec3(0.91, 0.85, 0.74);
        vec3 envAqua = vec3(0.38, 0.75, 0.67);
        vec3 envDeepSeaglass = vec3(0.10, 0.31, 0.28);

        float envGradFactor = R.y * 0.5 + 0.5;
        vec3 envReflection = mix(
          envDeepSeaglass,
          mix(envAqua, mix(envWarmChrome, envCream, smoothstep(0.4, 0.9, envGradFactor)), smoothstep(0.2, 0.6, envGradFactor)),
          smoothstep(-0.2, 0.8, R.y)
        );

        // Chromatic dispersion / refraction around fluid edges
        float edgeDispersion = (1.0 - abs(N.z)) * 0.25;
        vec3 dispersion = vec3(
          edgeDispersion * 0.18,
          edgeDispersion * 0.35,
          edgeDispersion * 0.30
        );

        // Compose warm chrome metal
        vec3 metalColor = envReflection * F;
        metalColor += specKey * vec3(1.0, 0.98, 0.92) * 1.4;
        metalColor += specMouse * vec3(0.98, 0.95, 0.86) * 1.1;
        metalColor += specBroad * vec3(0.85, 0.78, 0.66) * 0.35;
        metalColor += diffKey * vec3(0.15, 0.18, 0.16);
        metalColor += dispersion;

        // Subtle bevel contour darkening for 3D depth
        float bevelEdge = smoothstep(0.02, 0.18, h);
        metalColor *= bevelEdge;

        // Alpha transparency for seamless page blending
        float alpha = smoothstep(0.02, 0.09, h);

        gl_FragColor = vec4(metalColor, alpha);
      }
    `;

    function createShader(gl: WebGLRenderingContext, type: number, source: string) {
      const shader = gl.createShader(type);
      if (!shader) return null;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
        console.error("Shader compile error:", gl.getShaderInfoLog(shader));
        gl.deleteShader(shader);
        return null;
      }
      return shader;
    }

    const vs = createShader(gl, gl.VERTEX_SHADER, vsSource);
    const fs = createShader(gl, gl.FRAGMENT_SHADER, fsSource);
    if (!vs || !fs) return;

    const program = gl.createProgram();
    if (!program) return;
    gl.attachShader(program, vs);
    gl.attachShader(program, fs);
    gl.linkProgram(program);

    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      console.error("Program link error:", gl.getProgramInfoLog(program));
      return;
    }

    gl.useProgram(program);

    const posLoc = gl.getAttribLocation(program, "a_position");
    gl.enableVertexAttribArray(posLoc);
    gl.vertexAttribPointer(posLoc, 2, gl.FLOAT, false, 0, 0);

    // Uniform locations
    const resLoc = gl.getUniformLocation(program, "u_resolution");
    const timeLoc = gl.getUniformLocation(program, "u_time");
    const mouseLoc = gl.getUniformLocation(program, "u_mouse");
    const rippleIntLoc = gl.getUniformLocation(program, "u_ripple_intensity");
    const ripplePosLoc = gl.getUniformLocation(program, "u_ripple_pos");
    const modeLoc = gl.getUniformLocation(program, "u_mode");
    const redMotionLoc = gl.getUniformLocation(program, "u_reduced_motion");

    const startTime = performance.now();

    // IntersectionObserver to pause rendering when offscreen
    const obs = new IntersectionObserver(
      ([entry]) => {
        isVisibleRef.current = entry?.isIntersecting ?? true;
      },
      { threshold: 0.05 }
    );
    if (containerRef.current) obs.observe(containerRef.current);

    // WebGL context lost handler
    const handleContextLost = (e: Event) => {
      e.preventDefault();
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
    };
    canvas.addEventListener("webglcontextlost", handleContextLost);

    // Render loop
    const render = () => {
      if (!canvas) return;

      // Skip draw calls when scrolled off screen
      if (!isVisibleRef.current) {
        animFrameRef.current = requestAnimationFrame(render);
        return;
      }

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const width = canvas.clientWidth * dpr;
      const height = canvas.clientHeight * dpr;

      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
        gl.viewport(0, 0, width, height);
      }

      // Smooth mouse interpolation
      mouseRef.current.x += (mouseRef.current.targetX - mouseRef.current.x) * 0.08;
      mouseRef.current.y += (mouseRef.current.targetY - mouseRef.current.y) * 0.08;

      // Decay click ripple
      if (rippleRef.current.intensity > 0.005) {
        rippleRef.current.intensity *= 0.94;
      } else {
        rippleRef.current.intensity = 0;
      }

      const elapsed = (performance.now() - startTime) / 1000;

      gl.uniform2f(resLoc, width, height);
      gl.uniform1f(timeLoc, elapsed);
      gl.uniform2f(mouseLoc, mouseRef.current.x, mouseRef.current.y);
      gl.uniform1f(rippleIntLoc, rippleRef.current.intensity);
      gl.uniform2f(ripplePosLoc, rippleRef.current.x, rippleRef.current.y);

      const modeNum = mode === "liquid" ? 0.0 : mode === "pixels" ? 1.0 : 2.0;
      gl.uniform1f(modeLoc, modeNum);
      gl.uniform1f(redMotionLoc, motionReduced ? 1.0 : 0.0);

      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.drawArrays(gl.TRIANGLES, 0, 6);

      animFrameRef.current = requestAnimationFrame(render);
    };

    render();

    return () => {
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
      obs.disconnect();
      canvas.removeEventListener("webglcontextlost", handleContextLost);
      gl.deleteProgram(program);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      gl.deleteTexture(logoTexture);
      gl.deleteBuffer(posBuffer);
    };
  }, [mode, motionReduced]);

  return (
    <div
      ref={containerRef}
      className={className}
      style={{
        position: "relative",
        display: "inline-flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        userSelect: "none",
        width: size,
        maxWidth: "100%",
        perspective: 1200,
      }}
      onPointerEnter={() => setIsHovered(true)}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      onClick={handleClick}
    >
      {/* Ambient background glow orb */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          transition: "transform 700ms ease-out",
          background: `radial-gradient(circle at 50% 50%, rgba(96, 192, 171, 0.16) 0%, rgba(26, 80, 72, 0.08) 45%, transparent 70%)`,
          filter: "blur(40px)",
          transform: `scale(${isHovered ? 1.15 : 1.0})`,
        }}
      />

      {/* 3D Liquid Canvas Container */}
      <div
        style={{
          position: "relative",
          transition: "transform 300ms ease-out",
          cursor: "pointer",
          width: "min(100%, " + size + "px)",
          aspectRatio: "1 / 1",
          transform: `rotateX(${tilt.y}deg) rotateY(${tilt.x}deg)`,
          transformStyle: "preserve-3d",
        }}
      >
        {!webglSupported ? (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              width: "100%",
              height: "100%",
            }}
          >
            <PhiutoMark size={Math.min(size * 0.7, 280)} tile="none" ink={DEEP_SEAGLASS} />
          </div>
        ) : (
          <canvas
            ref={canvasRef}
            style={{
              width: "100%",
              height: "100%",
              aspectRatio: "1 / 1",
              display: "block",
              filter: "drop-shadow(0 20px 32px rgba(17, 40, 36, 0.12)) drop-shadow(0 4px 12px rgba(17, 40, 36, 0.08))",
            }}
          />
        )}

        {/* Subtle Warm Chrome Edge Highlight Beam */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            borderRadius: "50%",
            pointerEvents: "none",
            opacity: 0.4,
            mixBlendMode: "overlay",
            background: `radial-gradient(circle at ${mouseRef.current.targetX * 100}% ${(1 - mouseRef.current.targetY) * 100}%, rgba(255, 248, 238, 0.8) 0%, transparent 50%)`,
          }}
        />
      </div>

      {/* Badge Overlay */}
      {showBadge && (
        <div
          style={{
            marginTop: 8,
            display: "inline-flex",
            alignItems: "center",
            gap: 8,
            padding: "4px 12px",
            borderRadius: 9999,
            fontSize: 12,
            fontWeight: 600,
            letterSpacing: "0.08em",
            textTransform: "uppercase",
            transition: "all 300ms",
            fontFamily: "var(--font-sans)",
            background: "rgba(251, 251, 249, 0.85)",
            backdropFilter: "blur(12px)",
            WebkitBackdropFilter: "blur(12px)",
            border: "1px solid rgba(26, 80, 72, 0.14)",
            color: DEEP_SEAGLASS,
            boxShadow: "0 2px 10px rgba(17, 40, 36, 0.04)",
          }}
        >
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: "50%",
              background: AQUA_GREEN,
              boxShadow: `0 0 6px ${AQUA_GREEN}`,
            }}
          />
          <span style={{ letterSpacing: "0.08em" }}>3D Liquid Molten Chrome</span>
        </div>
      )}

      {/* Mode Controls */}
      {showControls && (
        <div
          style={{
            marginTop: 12,
            display: "flex",
            alignItems: "center",
            gap: 6,
            padding: 4,
            borderRadius: 9999,
            background: "rgba(242, 247, 245, 0.8)",
            border: "1px solid rgba(26, 80, 72, 0.12)",
          }}
        >
          {(["hybrid", "liquid", "pixels"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setMode(m);
              }}
              style={{
                padding: "2px 10px",
                borderRadius: 9999,
                fontSize: 11,
                fontWeight: 500,
                textTransform: "capitalize",
                transition: "all 200ms",
                cursor: "pointer",
                border: "none",
                fontFamily: "var(--font-sans)",
                background: mode === m ? DEEP_SEAGLASS : "transparent",
                color: mode === m ? "#ffffff" : SEAGLASS,
                boxShadow: mode === m ? "0 1px 4px rgba(26, 80, 72, 0.2)" : "none",
              }}
            >
              {m}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
