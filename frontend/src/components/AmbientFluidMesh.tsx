"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";

export interface AmbientFluidMeshProps {
  className?: string;
  style?: CSSProperties;
  opacity?: number;
  speedMultiplier?: number;
}

const VERTEX_SHADER_SOURCE = `
attribute vec2 a_position;
void main() {
  gl_Position = vec4(a_position, 0.0, 1.0);
}
`;

const FRAGMENT_SHADER_SOURCE = `
precision highp float;
uniform vec2 u_resolution;
uniform float u_time;
uniform vec3 u_color_deep;
uniform vec3 u_color_mid;
uniform vec3 u_color_pale;
uniform vec3 u_color_cream;
uniform float u_opacity;

vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec2 mod289(vec2 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec3 permute(vec3 x) { return mod289(((x*34.0)+1.0)*x); }

float snoise(vec2 v) {
  const vec4 C = vec4(0.211324865405187, 0.366025403784439, -0.577350269189626, 0.024390243902439);
  vec2 i  = floor(v + dot(v, C.yy));
  vec2 x0 = v - i + dot(i, C.xx);
  vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
  vec4 x12 = x0.xyxy + C.xxzz;
  x12.xy -= i1;
  i = mod289(i);
  vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));
  vec3 m = max(0.5 - vec3(dot(x0,x0), dot(x12.xy,x12.xy), dot(x12.zw,x12.zw)), 0.0);
  m = m*m;
  m = m*m;
  vec3 x = 2.0 * fract(p * C.www) - 1.0;
  vec3 h = abs(x) - 0.5;
  vec3 ox = floor(x + 0.5);
  vec3 a0 = x - ox;
  m *= 1.79284291400159 - 0.85373472095314 * (a0*a0 + h*h);
  vec3 g;
  g.x  = a0.x  * x0.x  + h.x  * x0.y;
  g.yz = a0.yz * x12.xz + h.yz * x12.yw;
  return 130.0 * dot(m, g);
}

float fbm(vec2 p) {
  float f = 0.0;
  float w = 0.5;
  for (int i = 0; i < 3; i++) {
    f += w * snoise(p);
    p *= 2.04;
    w *= 0.5;
  }
  return f;
}

void main() {
  vec2 uv = gl_FragCoord.xy / u_resolution.xy;
  float aspect = u_resolution.x / u_resolution.y;
  vec2 p = uv * vec2(aspect, 1.0) * 1.35;
  
  float t = u_time * 0.10;
  vec2 q = vec2(fbm(p + vec2(0.0, t)), fbm(p + vec2(4.8, 1.2 - t * 0.7)));
  vec2 r = vec2(fbm(p + 3.8 * q + vec2(1.5, 8.7 + t * 0.4)), fbm(p + 3.8 * q + vec2(7.9, 2.6 - t * 0.3)));
  
  float f = fbm(p + 2.8 * r);
  
  vec3 color = mix(u_color_cream, u_color_pale, clamp(f * 1.6, 0.0, 1.0));
  color = mix(color, u_color_mid, clamp(length(q) * 0.55, 0.0, 1.0));
  color = mix(color, u_color_deep, clamp(r.x * r.y * 1.15, 0.0, 1.0));
  
  gl_FragColor = vec4(color, u_opacity);
}
`;

function createShader(gl: WebGLRenderingContext, type: number, source: string): WebGLShader | null {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

export function AmbientFluidMesh({
  className,
  style,
  opacity = 0.22,
  speedMultiplier = 1.0,
}: AmbientFluidMeshProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [webglAvailable, setWebglAvailable] = useState(true);
  const isVisibleRef = useRef(true);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    // Check prefers-reduced-motion
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const gl = canvas.getContext("webgl", {
      alpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      preserveDrawingBuffer: false,
      powerPreference: "low-power",
    });

    if (!gl) {
      setWebglAvailable(false);
      return;
    }

    const vs = createShader(gl, gl.VERTEX_SHADER, VERTEX_SHADER_SOURCE);
    const fs = createShader(gl, gl.FRAGMENT_SHADER, FRAGMENT_SHADER_SOURCE);
    if (!vs || !fs) {
      setWebglAvailable(false);
      return;
    }

    const program = gl.createProgram();
    if (!program) {
      setWebglAvailable(false);
      return;
    }

    gl.attachShader(program, vs);
    gl.attachShader(program, fs);
    gl.linkProgram(program);

    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      gl.deleteProgram(program);
      setWebglAvailable(false);
      return;
    }

    gl.useProgram(program);

    // Fullscreen quad [-1, -1] to [1, 1]
    const positions = new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]);
    const posBuffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, posBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, positions, gl.STATIC_DRAW);

    const aPosLoc = gl.getAttribLocation(program, "a_position");
    gl.enableVertexAttribArray(aPosLoc);
    gl.vertexAttribPointer(aPosLoc, 2, gl.FLOAT, false, 0, 0);

    const uResLoc = gl.getUniformLocation(program, "u_resolution");
    const uTimeLoc = gl.getUniformLocation(program, "u_time");
    const uDeepLoc = gl.getUniformLocation(program, "u_color_deep");
    const uMidLoc = gl.getUniformLocation(program, "u_color_mid");
    const uPaleLoc = gl.getUniformLocation(program, "u_color_pale");
    const uCreamLoc = gl.getUniformLocation(program, "u_color_cream");
    const uOpacityLoc = gl.getUniformLocation(program, "u_opacity");

    // Palette values matching tokens.ts
    // Deep Seaglass #1a5048 -> [0.102, 0.314, 0.282]
    // Seaglass #3a8878 -> [0.227, 0.533, 0.471]
    // Pale Mint / Seafoam #a0d8cc -> [0.627, 0.847, 0.800]
    // Cream #fbfbf9 -> [0.984, 0.984, 0.976]
    gl.uniform3f(uDeepLoc, 0.102, 0.314, 0.282);
    gl.uniform3f(uMidLoc, 0.227, 0.533, 0.471);
    gl.uniform3f(uPaleLoc, 0.627, 0.847, 0.800);
    gl.uniform3f(uCreamLoc, 0.984, 0.984, 0.976);
    gl.uniform1f(uOpacityLoc, opacity);

    let animationFrameId: number;
    let startTime = performance.now();

    const handleResize = () => {
      if (!canvas || !gl) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      const displayWidth = Math.floor(canvas.clientWidth * dpr);
      const displayHeight = Math.floor(canvas.clientHeight * dpr);

      if (canvas.width !== displayWidth || canvas.height !== displayHeight) {
        canvas.width = displayWidth;
        canvas.height = displayHeight;
        gl.viewport(0, 0, displayWidth, displayHeight);
        gl.uniform2f(uResLoc, displayWidth, displayHeight);
      }
    };

    handleResize();

    const render = (now: number) => {
      if (!isVisibleRef.current) return;

      const elapsedSec = prefersReducedMotion ? 0 : ((now - startTime) / 1000) * speedMultiplier;
      gl.uniform1f(uTimeLoc, elapsedSec);
      gl.drawArrays(gl.TRIANGLES, 0, 6);

      if (!prefersReducedMotion) {
        animationFrameId = requestAnimationFrame(render);
      }
    };

    // Initial render
    render(startTime);

    // IntersectionObserver to pause rendering when canvas is scrolled off-screen
    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        const isVisible = entry ? entry.isIntersecting : true;
        isVisibleRef.current = isVisible;
        if (isVisible && !prefersReducedMotion) {
          startTime = performance.now();
          cancelAnimationFrame(animationFrameId);
          animationFrameId = requestAnimationFrame(render);
        }
      },
      { threshold: 0.05 }
    );

    observer.observe(canvas);

    window.addEventListener("resize", handleResize, { passive: true });

    const handleContextLost = (e: Event) => {
      e.preventDefault();
      cancelAnimationFrame(animationFrameId);
    };

    canvas.addEventListener("webglcontextlost", handleContextLost);

    return () => {
      cancelAnimationFrame(animationFrameId);
      observer.disconnect();
      window.removeEventListener("resize", handleResize);
      canvas.removeEventListener("webglcontextlost", handleContextLost);

      // Clean GPU memory
      gl.deleteBuffer(posBuffer);
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      gl.deleteProgram(program);
    };
  }, [opacity, speedMultiplier]);

  if (!webglAvailable) {
    // Graceful CSS fallback for headless/unsupported environments
    return (
      <div
        aria-hidden="true"
        className={className}
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          background: "radial-gradient(circle at 60% 40%, rgba(160, 216, 204, 0.18) 0%, rgba(26, 80, 72, 0.08) 50%, transparent 80%)",
          zIndex: 0,
          ...style,
        }}
      />
    );
  }

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className={className}
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        pointerEvents: "none",
        zIndex: 0,
        ...style,
      }}
    />
  );
}
