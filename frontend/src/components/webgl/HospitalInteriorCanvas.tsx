import React, { Component, useEffect, useState } from "react";
import { Canvas } from "@react-three/fiber";
import * as THREE from "three";
import { HospitalInteriorScene, type InteriorViewMode } from "./HospitalInteriorScene";
import { liquidGlassStore } from "./LiquidGlassStore";

interface BoundaryState {
  hasError: boolean;
}

class CanvasErrorBoundary extends Component<{ children: React.ReactNode }, BoundaryState> {
  state: BoundaryState = { hasError: false };
  static getDerivedStateFromError(): BoundaryState {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) {
      return <div className="w-full h-full glass-atmosphere-bg" aria-hidden="true" />;
    }
    return this.props.children;
  }
}

export function detectWebGL(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const canvas = document.createElement("canvas");
    return Boolean(window.WebGL2RenderingContext && (canvas.getContext("webgl2") || canvas.getContext("webgl")));
  } catch {
    return false;
  }
}

export const HospitalInteriorCanvas: React.FC<{
  mode: InteriorViewMode;
  selectedDeptCode?: string;
  className?: string;
}> = ({ mode, selectedDeptCode, className = "w-full h-full" }) => {
  const [webglOk] = useState(() => detectWebGL());
  const [tabVisible, setTabVisible] = useState(true);
  const [reducedMotion, setReducedMotion] = useState(liquidGlassStore.reducedMotion);

  useEffect(() => {
    const onVis = () => setTabVisible(!document.hidden);
    document.addEventListener("visibilitychange", onVis);
    const unsub = liquidGlassStore.subscribe(() => setReducedMotion(liquidGlassStore.reducedMotion));
    return () => {
      document.removeEventListener("visibilitychange", onVis);
      unsub();
    };
  }, []);

  if (!webglOk) {
    return <div className={`${className} glass-atmosphere-bg`} aria-hidden="true" />;
  }

  return (
    <CanvasErrorBoundary>
      <div className={className} aria-hidden="true">
        <Canvas
          dpr={[1, 1.65]}
          frameloop={!tabVisible ? "never" : reducedMotion ? "demand" : "always"}
          camera={{ position: [-1.35, 2.25, 9.6], fov: 46, near: 0.1, far: 80 }}
          gl={{
            antialias: true,
            powerPreference: "high-performance",
            toneMapping: THREE.ACESFilmicToneMapping,
            toneMappingExposure: 1.05,
          }}
        >
          <HospitalInteriorScene mode={mode} selectedDeptCode={selectedDeptCode} />
        </Canvas>
      </div>
    </CanvasErrorBoundary>
  );
};
