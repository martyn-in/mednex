import React, { useMemo, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import { Environment, Float, Lightformer, MeshTransmissionMaterial } from "@react-three/drei";
import * as THREE from "three";
import { liquidGlassStore } from "./LiquidGlassStore";

export type SculptureTheme = "entry" | "doctor" | "clinician" | "admin";

const THEME_PALETTES: Record<
  SculptureTheme,
  {
    glassTint: string;
    ribbonTint: string;
    coreAccent: string;
    auraInner: string;
    auraOuter: string;
    bgFog: string;
  }
> = {
  entry: {
    glassTint: "#DDF4F7",
    ribbonTint: "#9BE5DF",
    coreAccent: "#075E63",
    auraInner: "#80DDD5",
    auraOuter: "#EAF6FA",
    bgFog: "#EEF5F8",
  },
  doctor: {
    glassTint: "#CBD9E8",
    ribbonTint: "#7DA7D9",
    coreAccent: "#1E4B7A",
    auraInner: "#5386B8",
    auraOuter: "#0B2239",
    bgFog: "#091C2C",
  },
  clinician: {
    glassTint: "#D4F5EE",
    ribbonTint: "#5FD4C2",
    coreAccent: "#008B7D",
    auraInner: "#80DDD5",
    auraOuter: "#EBF8F5",
    bgFog: "#ECF7F4",
  },
  admin: {
    glassTint: "#E5ECEF",
    ribbonTint: "#B2C5CE",
    coreAccent: "#334E5C",
    auraInner: "#C5D4DB",
    auraOuter: "#F5F8FA",
    bgFog: "#F2F5F7",
  },
};

const FresnelAuraShader = {
  vertexShader: `
    varying vec3 vNormal;
    varying vec3 vViewPos;
    void main() {
      vNormal = normalize(normalMatrix * normal);
      vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
      vViewPos = -mvPos.xyz;
      gl_Position = projectionMatrix * mvPos;
    }
  `,
  fragmentShader: `
    uniform vec3 uInner;
    uniform vec3 uOuter;
    uniform float uTime;
    varying vec3 vNormal;
    varying vec3 vViewPos;
    void main() {
      vec3 V = normalize(vViewPos);
      float rim = 1.0 - max(dot(normalize(vNormal), V), 0.0);
      float pulse = 0.85 + 0.15 * sin(uTime * 0.9);
      float glow = pow(rim, 2.2) * pulse;
      vec3 col = mix(uInner, uOuter, rim);
      gl_FragColor = vec4(col, glow * 0.34);
    }
  `,
};

function createMedicalSculptureCross(): THREE.ExtrudeGeometry {
  const s = new THREE.Shape();
  const arm = 0.24;
  const len = 0.68;
  const r = 0.12;
  // Soft rounded cross silhouette representing connected care
  s.moveTo(-arm + r, len);
  s.lineTo(arm - r, len);
  s.quadraticCurveTo(arm, len, arm, len - r);
  s.lineTo(arm, arm);
  s.lineTo(len - r, arm);
  s.quadraticCurveTo(len, arm, len, arm - r);
  s.lineTo(len, -arm + r);
  s.quadraticCurveTo(len, -arm, len - r, -arm);
  s.lineTo(arm, -arm);
  s.lineTo(arm, -len + r);
  s.quadraticCurveTo(arm, -len, arm - r, -len);
  s.lineTo(-arm + r, -len);
  s.quadraticCurveTo(-arm, -len, -arm, -len + r);
  s.lineTo(-arm, -arm);
  s.lineTo(-len + r, -arm);
  s.quadraticCurveTo(-len, -arm, -len, -arm + r);
  s.lineTo(-len, arm - r);
  s.quadraticCurveTo(-len, arm, -len + r, arm);
  s.lineTo(-arm, arm);
  s.lineTo(-arm, len - r);
  s.quadraticCurveTo(-arm, len, -arm + r, len);
  s.closePath();

  const geo = new THREE.ExtrudeGeometry(s, {
    depth: 0.22,
    bevelEnabled: true,
    bevelThickness: 0.09,
    bevelSize: 0.08,
    bevelSegments: 8,
    curveSegments: 24,
  });
  geo.center();
  return geo;
}

function createFlowingRibbonGeometry(phaseOffset: number, radiusX: number, radiusY: number, tubeRadius: number): THREE.TubeGeometry {
  const pts: THREE.Vector3[] = [];
  const count = 48;
  for (let i = 0; i < count; i++) {
    const t = (i / count) * Math.PI * 2;
    const x = Math.cos(t) * radiusX + Math.sin(t * 2 + phaseOffset) * 0.42;
    const y = Math.sin(t) * radiusY + Math.cos(t * 2 - phaseOffset) * 0.36;
    const z = Math.sin(t * 2 + phaseOffset) * 1.15;
    pts.push(new THREE.Vector3(x, y, z));
  }
  const curve = new THREE.CatmullRomCurve3(pts, true);
  return new THREE.TubeGeometry(curve, 140, tubeRadius, 24, true);
}

export const LiquidSculptureScene: React.FC<{ theme?: SculptureTheme }> = ({ theme = "entry" }) => {
  const palette = THEME_PALETTES[theme];
  const groupRef = useRef<THREE.Group>(null);
  const ringARef = useRef<THREE.Mesh>(null);
  const ringBRef = useRef<THREE.Mesh>(null);
  const auraMatRef = useRef<THREE.ShaderMaterial>(null);

  const { camera } = useThree();

  const crossGeo = useMemo(() => createMedicalSculptureCross(), []);
  const ribbonA = useMemo(() => createFlowingRibbonGeometry(0.0, 2.75, 1.85, 0.14), []);
  const ribbonB = useMemo(() => createFlowingRibbonGeometry(Math.PI * 0.65, 3.25, 2.25, 0.095), []);

  const auraUniforms = useMemo(
    () => ({
      uInner: { value: new THREE.Color(palette.auraInner) },
      uOuter: { value: new THREE.Color(palette.auraOuter) },
      uTime: { value: 0 },
    }),
    [palette.auraInner, palette.auraOuter]
  );

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.05);
    const t = state.clock.getElapsedTime();
    const rm = liquidGlassStore.reducedMotion;
    const px = rm ? 0 : liquidGlassStore.pointer.x;
    const py = rm ? 0 : liquidGlassStore.pointer.y;

    // Subtle cursor-responsive camera drift
    camera.position.x = THREE.MathUtils.lerp(camera.position.x, px * 0.45, dt * 2.2);
    camera.position.y = THREE.MathUtils.lerp(camera.position.y, py * 0.32 + 0.1, dt * 2.2);
    camera.lookAt(0, 0, 0);

    if (groupRef.current) {
      const targetRotY = px * 0.24 + (rm ? 0 : t * 0.11);
      const targetRotX = -py * 0.16 + (rm ? 0 : Math.sin(t * 0.35) * 0.06);
      groupRef.current.rotation.y = THREE.MathUtils.lerp(groupRef.current.rotation.y, targetRotY, dt * 2.0);
      groupRef.current.rotation.x = THREE.MathUtils.lerp(groupRef.current.rotation.x, targetRotX, dt * 2.0);
    }

    if (ringARef.current && !rm) {
      ringARef.current.rotation.z = t * 0.12;
      ringARef.current.rotation.x = Math.sin(t * 0.28) * 0.25;
    }
    if (ringBRef.current && !rm) {
      ringBRef.current.rotation.z = -t * 0.09;
      ringBRef.current.rotation.y = Math.cos(t * 0.24) * 0.32;
    }
    if (auraMatRef.current) {
      auraMatRef.current.uniforms.uTime.value = rm ? 0 : t;
      auraMatRef.current.uniforms.uInner.value.set(palette.auraInner);
      auraMatRef.current.uniforms.uOuter.value.set(palette.auraOuter);
    }
  });

  return (
    <>
      <ambientLight intensity={theme === "doctor" ? 0.55 : 0.85} />
      <directionalLight position={[5, 6, 6]} intensity={theme === "doctor" ? 1.25 : 1.5} color="#FFFFFF" />
      <directionalLight position={[-6, -3, 4]} intensity={0.7} color={palette.ribbonTint} />
      <pointLight position={[0, 1.8, 3.5]} intensity={1.1} distance={14} color={palette.auraInner} />

      {/* Local procedural studio environment — 100% offline, zero remote HDR dependency */}
      <Environment resolution={128} frames={1}>
        <Lightformer form="rect" intensity={2.6} color="#FFFFFF" position={[0, 6, 4]} scale={[12, 6, 1]} rotation={[Math.PI / 3, 0, 0]} />
        <Lightformer form="circle" intensity={2.0} color={palette.ribbonTint} position={[-6, 2, -2]} scale={5} />
        <Lightformer form="rect" intensity={1.6} color="#E6F4FA" position={[6, -2, 3]} scale={[6, 8, 1]} rotation={[0, -Math.PI / 3, 0]} />
      </Environment>

      <group ref={groupRef} position={[0, 0.05, 0]}>
        {/* Central Refractive Liquid-Glass Medical Emblem */}
        <Float speed={1.3} rotationIntensity={0.18} floatIntensity={0.28}>
          <mesh geometry={crossGeo} scale={1.18}>
            <MeshTransmissionMaterial
              backside
              samples={4}
              resolution={256}
              thickness={0.85}
              roughness={0.07}
              ior={1.42}
              chromaticAberration={0.045}
              anisotropy={0.2}
              distortion={0.14}
              distortionScale={0.28}
              temporalDistortion={0.06}
              color={palette.glassTint}
              attenuationColor={palette.coreAccent}
              attenuationDistance={3.2}
            />
          </mesh>
        </Float>

        {/* Primary Flowing Translucent Glass Ribbon */}
        <mesh ref={ringARef} geometry={ribbonA}>
          <MeshTransmissionMaterial
            samples={3}
            resolution={192}
            thickness={0.45}
            roughness={0.1}
            ior={1.36}
            chromaticAberration={0.03}
            color={palette.ribbonTint}
            attenuationColor={palette.coreAccent}
            attenuationDistance={2.8}
          />
        </mesh>

        {/* Secondary Orbiting Crystal Ribbon */}
        <mesh ref={ringBRef} geometry={ribbonB}>
          <meshPhysicalMaterial
            color={palette.glassTint}
            roughness={0.12}
            metalness={0.08}
            transmission={0.78}
            transparent
            opacity={0.72}
            ior={1.34}
            thickness={0.35}
            clearcoat={1}
            clearcoatRoughness={0.08}
          />
        </mesh>

        {/* Subtle Fresnel Glass Aura Sphere */}
        <mesh scale={3.9}>
          <sphereGeometry args={[1, 40, 40]} />
          <shaderMaterial
            ref={auraMatRef}
            uniforms={auraUniforms}
            vertexShader={FresnelAuraShader.vertexShader}
            fragmentShader={FresnelAuraShader.fragmentShader}
            transparent
            depthWrite={false}
            blending={THREE.AdditiveBlending}
          />
        </mesh>
      </group>
    </>
  );
};
