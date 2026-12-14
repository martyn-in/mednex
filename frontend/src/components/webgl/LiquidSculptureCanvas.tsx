import React, { Component, useEffect, useState } from "react";
import { Canvas } from "@react-three/fiber";
import * as THREE from "three";
import { detectWebGL } from "./HospitalInteriorCanvas";
import { liquidGlassStore } from "./LiquidGlassStore";
import { LiquidSculptureScene, type SculptureTheme } from "./LiquidSculptureScene";

class SculptureErrorBoundary extends Component<
  { children: React.ReactNode; fallbackClassName: string },
  { hasError: boolean }
> {
  state = { hasError: false };
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) {
      return <div className={`w-full h-full ${this.props.fallbackClassName}`} aria-hidden="true" />;
    }
    return this.props.children;
  }
}

export const LiquidSculptureCanvas: React.FC<{
  theme?: SculptureTheme;
  className?: string;
}> = ({ theme = "entry", className = "w-full h-full" }) => {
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

  const fallbackCls =
    theme === "doctor"
      ? "bg-gradient-to-br from-[#071827] via-[#0D2538] to-[#103D46]"
      : "glass-atmosphere-bg";

  if (!webglOk) {
    return <div className={`${className} ${fallbackCls}`} aria-hidden="true" />;
  }

  return (
    <SculptureErrorBoundary fallbackClassName={fallbackCls}>
      <div className={className} aria-hidden="true">
        <Canvas
          dpr={[1, 1.6]}
          frameloop={!tabVisible ? "never" : reducedMotion ? "demand" : "always"}
          camera={{ position: [0, 0.1, 7.6], fov: 42, near: 0.1, far: 50 }}
          gl={{
            alpha: true,
            antialias: true,
            powerPreference: "high-performance",
            toneMapping: THREE.ACESFilmicToneMapping,
            toneMappingExposure: 1.06,
          }}
        >
          <LiquidSculptureScene theme={theme} />
        </Canvas>
      </div>
    </SculptureErrorBoundary>
  );
};
