import React, { useEffect, useMemo, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { INTERIOR_SUITES, liquidGlassStore, type InteriorSuiteConfig } from "./LiquidGlassStore";

export type InteriorViewMode = "landing" | "workspace-overview" | "workspace-departments" | "ambient";

function createPillShape(width: number, depth: number): THREE.Shape {
  const hw = width / 2;
  const hd = depth / 2;
  const r = Math.min(hw, hd) * 0.92;
  const s = new THREE.Shape();
  s.moveTo(-hw + r, -hd);
  s.lineTo(hw - r, -hd);
  s.absarc(hw - r, 0, r, -Math.PI / 2, Math.PI / 2, false);
  s.lineTo(-hw + r, hd);
  s.absarc(-hw + r, 0, r, Math.PI / 2, (Math.PI * 3) / 2, false);
  s.closePath();
  return s;
}

const CorridorLightShader = {
  vertexShader: `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: `
    uniform float uTime;
    uniform float uPulseSpeed;
    uniform vec3 uBase;
    uniform vec3 uGlow;
    varying vec2 vUv;

    void main() {
      float flow = fract(vUv.x * 2.0 - uTime * uPulseSpeed);
      float beam = smoothstep(0.0, 0.22, flow) * smoothstep(0.55, 0.22, flow);
      vec3 col = mix(uBase, uGlow, beam * 0.85);
      float alpha = 0.28 + beam * 0.62;
      gl_FragColor = vec4(col, alpha);
    }
  `,
};

const SkyDomeInteriorShader = {
  vertexShader: `
    varying vec3 vWorldPos;
    void main() {
      vec4 wp = modelMatrix * vec4(position, 1.0);
      vWorldPos = wp.xyz;
      gl_Position = projectionMatrix * viewMatrix * wp;
    }
  `,
  fragmentShader: `
    uniform vec3 uZenith;
    uniform vec3 uHorizon;
    varying vec3 vWorldPos;
    void main() {
      float h = clamp(normalize(vWorldPos).y * 1.4 + 0.15, 0.0, 1.0);
      gl_FragColor = vec4(mix(uHorizon, uZenith, h), 1.0);
    }
  `,
};

const StudioEnvSetup: React.FC = () => {
  const { scene } = useThree();
  useEffect(() => {
    if (typeof document === "undefined") return;
    const canvas = document.createElement("canvas");
    canvas.width = 128;
    canvas.height = 64;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const grad = ctx.createLinearGradient(0, 0, 0, 64);
    grad.addColorStop(0, "#FFFFFF");
    grad.addColorStop(0.45, "#EAF6FA");
    grad.addColorStop(0.65, "#80DDD5");
    grad.addColorStop(1, "#D5DFE5");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 128, 64);

    const tex = new THREE.CanvasTexture(canvas);
    tex.mapping = THREE.EquirectangularReflectionMapping;
    tex.colorSpace = THREE.SRGBColorSpace;
    const prev = scene.environment;
    scene.environment = tex;
    return () => {
      scene.environment = prev;
      tex.dispose();
    };
  }, [scene]);
  return null;
};

const TriageReceptionIsland: React.FC = () => {
  const { deskGeo, capGeo, plinthGeo, glassArcGeo } = useMemo(() => {
    const outer = createPillShape(4.4, 2.0);
    const desk = new THREE.ExtrudeGeometry(outer, {
      depth: 0.92,
      bevelEnabled: true,
      bevelThickness: 0.05,
      bevelSize: 0.05,
      bevelSegments: 5,
      curveSegments: 36,
    });
    desk.rotateX(-Math.PI / 2);

    const capShape = createPillShape(4.65, 2.24);
    const cap = new THREE.ExtrudeGeometry(capShape, {
      depth: 0.09,
      bevelEnabled: true,
      bevelThickness: 0.03,
      bevelSize: 0.04,
      bevelSegments: 4,
      curveSegments: 36,
    });
    cap.rotateX(-Math.PI / 2);

    const plShape = createPillShape(4.0, 1.72);
    const pl = new THREE.ExtrudeGeometry(plShape, {
      depth: 0.08,
      bevelEnabled: false,
      curveSegments: 32,
    });
    pl.rotateX(-Math.PI / 2);

    const gShape = createPillShape(3.5, 0.08);
    const gGeo = new THREE.ExtrudeGeometry(gShape, {
      depth: 0.56,
      bevelEnabled: true,
      bevelThickness: 0.02,
      bevelSize: 0.02,
      bevelSegments: 3,
      curveSegments: 24,
    });

    return { deskGeo: desk, capGeo: cap, plinthGeo: pl, glassArcGeo: gGeo };
  }, []);

  return (
    <group position={[0, 0, 1.6]}>
      <mesh geometry={plinthGeo} position={[0, 0.02, 0]}>
        <meshStandardMaterial color="#075E63" emissive="#80DDD5" emissiveIntensity={0.6} roughness={0.3} />
      </mesh>
      <mesh geometry={deskGeo} position={[0, 0.08, 0]} receiveShadow>
        <meshStandardMaterial color="#F1F5F8" roughness={0.34} metalness={0.08} />
      </mesh>
      <mesh geometry={capGeo} position={[0, 1.0, 0]}>
        <meshStandardMaterial color="#FFFFFF" roughness={0.18} metalness={0.15} />
      </mesh>
      <mesh geometry={glassArcGeo} position={[0, 1.09, -0.35]}>
        <meshPhysicalMaterial
          color="#EAF6FA"
          roughness={0.08}
          metalness={0.05}
          clearcoat={1}
          transparent
          opacity={0.55}
        />
      </mesh>
      {[-1.15, 0, 1.15].map((x, idx) => (
        <group key={idx} position={[x, 1.24, 0.16]} rotation={[-0.28, 0, 0]}>
          <mesh>
            <boxGeometry args={[0.64, 0.36, 0.028]} />
            <meshStandardMaterial color="#091C26" roughness={0.22} metalness={0.65} />
          </mesh>
          <mesh position={[0, 0, 0.018]}>
            <planeGeometry args={[0.58, 0.3]} />
            <meshBasicMaterial color={idx === 1 ? "#80DDD5" : "#CFECEE"} />
          </mesh>
        </group>
      ))}
    </group>
  );
};

const SuiteInteriorArtwork: React.FC<{ code: string; highlighted: boolean }> = ({ code, highlighted }) => {
  const ecgGeo = useMemo(() => {
    const c = new THREE.CatmullRomCurve3([
      new THREE.Vector3(-0.85, 0, 0),
      new THREE.Vector3(-0.35, 0, 0),
      new THREE.Vector3(-0.18, 0.28, 0),
      new THREE.Vector3(-0.04, -0.34, 0),
      new THREE.Vector3(0.14, 0.56, 0),
      new THREE.Vector3(0.28, -0.25, 0),
      new THREE.Vector3(0.45, 0.08, 0),
      new THREE.Vector3(0.85, 0, 0),
    ]);
    return new THREE.TubeGeometry(c, 36, 0.032, 8, false);
  }, []);

  const glowIntensity = highlighted ? 1.15 : 0.42;

  switch (code) {
    case "EMG":
      return (
        <group position={[0, 1.5, -0.26]}>
          <mesh position={[0, 0.45, 0]}>
            <torusGeometry args={[0.42, 0.045, 16, 48]} />
            <meshStandardMaterial color="#B91C1C" emissive="#EF4444" emissiveIntensity={glowIntensity} />
          </mesh>
          <mesh position={[0, -0.35, 0]}>
            <cylinderGeometry args={[0.32, 0.38, 0.72, 24]} />
            <meshStandardMaterial color="#E6EEF2" roughness={0.28} metalness={0.35} />
          </mesh>
        </group>
      );
    case "CAR":
      return (
        <group position={[0, 1.55, -0.28]}>
          <mesh geometry={ecgGeo} position={[0, 0.15, 0]}>
            <meshStandardMaterial color="#075E63" emissive="#80DDD5" emissiveIntensity={glowIntensity} />
          </mesh>
          <mesh position={[0, -0.55, 0]}>
            <cylinderGeometry args={[0.46, 0.5, 0.58, 24]} />
            <meshPhysicalMaterial color="#D4F0EE" roughness={0.18} clearcoat={1} />
          </mesh>
        </group>
      );
    case "NEU":
      return (
        <group position={[0, 1.52, -0.28]}>
          <mesh>
            <torusGeometry args={[0.68, 0.11, 20, 48]} />
            <meshPhysicalMaterial color="#EAF6FA" roughness={0.16} metalness={0.15} clearcoat={1} />
          </mesh>
          <mesh>
            <torusGeometry args={[0.46, 0.035, 16, 48]} />
            <meshStandardMaterial color="#075E63" emissive="#80DDD5" emissiveIntensity={glowIntensity} />
          </mesh>
        </group>
      );
    case "PUL":
      return (
        <group position={[0, 1.48, -0.28]}>
          {[-0.6, -0.3, 0, 0.3, 0.6].map((x) => (
            <mesh key={x} position={[x, 0, 0]}>
              <boxGeometry args={[0.08, 1.65, 0.12]} />
              <meshPhysicalMaterial
                color="#CBEBF0"
                emissive="#80DDD5"
                emissiveIntensity={highlighted ? 0.55 : 0.18}
                roughness={0.14}
              />
            </mesh>
          ))}
        </group>
      );
    case "ORT":
      return (
        <group position={[0, 1.45, -0.28]}>
          <mesh>
            <torusGeometry args={[0.72, 0.065, 16, 48, Math.PI]} />
            <meshStandardMaterial color="#9FB3BE" metalness={0.72} roughness={0.22} />
          </mesh>
          <mesh position={[0, -0.22, 0]}>
            <boxGeometry args={[1.35, 0.08, 0.24]} />
            <meshStandardMaterial color="#075E63" emissive="#80DDD5" emissiveIntensity={glowIntensity * 0.6} />
          </mesh>
        </group>
      );
    case "PED":
      return (
        <group position={[0, 1.25, -0.28]}>
          <mesh position={[-0.36, -0.2, 0]}>
            <sphereGeometry args={[0.32, 24, 24]} />
            <meshStandardMaterial color="#80DDD5" emissive="#80DDD5" emissiveIntensity={0.25} roughness={0.3} />
          </mesh>
          <mesh position={[0.36, -0.28, 0]}>
            <sphereGeometry args={[0.24, 24, 24]} />
            <meshStandardMaterial color="#F7E3C6" emissive="#F5C98E" emissiveIntensity={0.22} roughness={0.35} />
          </mesh>
        </group>
      );
    case "ENT":
      return (
        <group position={[0, 1.54, -0.28]}>
          {[0.58, 0.38, 0.18].map((r, i) => (
            <mesh key={r} position={[0, 0, i * 0.05]}>
              <torusGeometry args={[r, 0.032, 16, 40]} />
              <meshStandardMaterial color="#075E63" emissive="#80DDD5" emissiveIntensity={glowIntensity * 0.7} />
            </mesh>
          ))}
        </group>
      );
    default:
      return (
        <group position={[0, 1.38, -0.28]}>
          {[-0.45, 0.45].map((x) => (
            <mesh key={x} position={[x, 0, 0]}>
              <cylinderGeometry args={[0.22, 0.26, 1.25, 20]} />
              <meshPhysicalMaterial color="#DFEEF3" roughness={0.2} clearcoat={0.85} />
            </mesh>
          ))}
        </group>
      );
  }
};

const ClinicalSuitePortal: React.FC<{ suite: InteriorSuiteConfig; highlighted: boolean }> = ({
  suite,
  highlighted,
}) => {
  const lightBladeRef = useRef<THREE.MeshStandardMaterial>(null);
  const innerWarmthRef = useRef<THREE.MeshStandardMaterial>(null);

  useFrame((_, delta) => {
    if (lightBladeRef.current) {
      const target = highlighted ? 1.55 : 0.32;
      lightBladeRef.current.emissiveIntensity = THREE.MathUtils.damp(
        lightBladeRef.current.emissiveIntensity,
        target,
        5,
        delta
      );
    }
    if (innerWarmthRef.current) {
      const target = highlighted ? 0.65 : 0.25;
      innerWarmthRef.current.emissiveIntensity = THREE.MathUtils.damp(
        innerWarmthRef.current.emissiveIntensity,
        target,
        5,
        delta
      );
    }
  });

  return (
    <group position={suite.doorPosition} rotation={[0, suite.doorRotationY, 0]}>
      <mesh position={[0, 1.5, -0.48]}>
        <planeGeometry args={[2.5, 2.9]} />
        <meshStandardMaterial
          ref={innerWarmthRef}
          color={suite.code === "EMG" ? "#FDF1F1" : suite.code === "PED" ? "#FAF5EA" : "#F0F7F9"}
          emissive={suite.code === "EMG" ? "#FDE2E2" : "#E6F4F6"}
          emissiveIntensity={0.25}
          roughness={0.8}
        />
      </mesh>
      <SuiteInteriorArtwork code={suite.code} highlighted={highlighted} />
      <mesh position={[-1.32, 1.55, 0]}>
        <boxGeometry args={[0.14, 3.1, 0.28]} />
        <meshStandardMaterial color="#C8D3DA" roughness={0.28} metalness={0.68} />
      </mesh>
      <mesh position={[1.32, 1.55, 0]}>
        <boxGeometry args={[0.14, 3.1, 0.28]} />
        <meshStandardMaterial color="#C8D3DA" roughness={0.28} metalness={0.68} />
      </mesh>
      <mesh position={[0, 3.04, 0]}>
        <boxGeometry args={[2.78, 0.16, 0.32]} />
        <meshStandardMaterial color="#E6EEF2" roughness={0.3} metalness={0.25} />
      </mesh>
      {[-0.58, 0.58].map((x, idx) => (
        <mesh key={idx} position={[x, 1.48, 0.02]}>
          <boxGeometry args={[1.12, 2.86, 0.05]} />
          <meshPhysicalMaterial
            color={highlighted ? "#D4F2F0" : "#E6F1F5"}
            roughness={0.14}
            metalness={0.08}
            clearcoat={1}
            transparent
            opacity={0.58}
          />
        </mesh>
      ))}
      <mesh position={[-1.44, 1.5, 0.12]}>
        <boxGeometry args={[0.06, 2.6, 0.06]} />
        <meshStandardMaterial
          ref={lightBladeRef}
          color={suite.accentHex}
          emissive={highlighted ? "#80DDD5" : suite.accentHex}
          emissiveIntensity={0.32}
          roughness={0.2}
        />
      </mesh>
    </group>
  );
};

const InteriorConciergeArchitecture: React.FC<{ activeDeptCode?: string }> = ({ activeDeptCode }) => {
  const pathMatRefs = useRef<Array<THREE.ShaderMaterial | null>>([]);
  const selectedCode = (activeDeptCode || liquidGlassStore.selectedDeptCode).toUpperCase();

  const { ribGeo, pathGeos, benchGeo } = useMemo(() => {
    const archCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(-7.4, 0, 0),
      new THREE.Vector3(-7.0, 3.8, 0),
      new THREE.Vector3(-3.6, 5.75, 0),
      new THREE.Vector3(0, 6.25, 0),
      new THREE.Vector3(3.6, 5.75, 0),
      new THREE.Vector3(7.0, 3.8, 0),
      new THREE.Vector3(7.4, 0, 0),
    ]);
    const rGeo = new THREE.TubeGeometry(archCurve, 40, 0.14, 10, false);

    const trunk = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0, 0.015, 11.5),
      new THREE.Vector3(0, 0.015, 1.6),
      new THREE.Vector3(0, 0.015, -14.0),
    ]);
    const pGeos = [new THREE.TubeGeometry(trunk, 40, 0.045, 8, false)];
    INTERIOR_SUITES.forEach((s) => {
      const originZ = Math.max(-13.8, Math.min(7.5, s.doorPosition[2]));
      const c = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0, 0.015, originZ),
        new THREE.Vector3(s.doorPosition[0] * 0.45, 0.015, s.doorPosition[2]),
        new THREE.Vector3(s.doorPosition[0] * 0.88, 0.015, s.doorPosition[2]),
      ]);
      pGeos.push(new THREE.TubeGeometry(c, 20, 0.028, 6, false));
    });

    const bShape = createPillShape(2.1, 0.72);
    const bGeo = new THREE.ExtrudeGeometry(bShape, {
      depth: 0.42,
      bevelEnabled: true,
      bevelThickness: 0.05,
      bevelSize: 0.05,
      bevelSegments: 4,
      curveSegments: 20,
    });
    bGeo.rotateX(-Math.PI / 2);

    return { ribGeo: rGeo, pathGeos: pGeos, benchGeo: bGeo };
  }, []);

  const pathUniforms = useMemo(
    () =>
      pathGeos.map((_, i) => ({
        uTime: { value: i * 0.5 },
        uPulseSpeed: { value: i === 0 ? 0.22 : 0.3 },
        uBase: { value: new THREE.Color("#075E63") },
        uGlow: { value: new THREE.Color("#80DDD5") },
      })),
    [pathGeos]
  );

  useFrame(({ clock }) => {
    if (liquidGlassStore.reducedMotion) return;
    const t = clock.getElapsedTime();
    pathMatRefs.current.forEach((m) => {
      if (m) m.uniforms.uTime.value = t;
    });
  });

  const archZPositions = [-15.5, -11.5, -7.5, -3.5, 0.5, 4.5, 8.5];

  return (
    <group>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, -2]}>
        <planeGeometry args={[28, 44]} />
        <meshStandardMaterial color="#EFF4F7" roughness={0.28} metalness={0.08} />
      </mesh>
      <mesh position={[0, 2.0, -3.5]} rotation={[Math.PI / 2, 0, 0]} scale={[7.45, 1, 4.4]}>
        <cylinderGeometry args={[1, 1, 32, 32, 1, true, -Math.PI / 2, Math.PI]} />
        <meshPhysicalMaterial
          color="#EAF6FA"
          roughness={0.14}
          metalness={0.04}
          transparent
          opacity={0.36}
          side={THREE.DoubleSide}
        />
      </mesh>
      {archZPositions.map((z) => (
        <mesh key={z} geometry={ribGeo} position={[0, 0, z]}>
          <meshStandardMaterial color="#DCE5EA" roughness={0.32} metalness={0.22} />
        </mesh>
      ))}
      {[-6.55, 6.55].map((x) => (
        <group key={x} position={[x, 3.35, -3.5]}>
          <mesh>
            <boxGeometry args={[0.06, 0.95, 28]} />
            <meshPhysicalMaterial color="#DCF0F4" roughness={0.08} transparent opacity={0.42} />
          </mesh>
          <mesh position={[0, -0.5, 0]}>
            <boxGeometry args={[0.9, 0.18, 28]} />
            <meshStandardMaterial color="#E6EEF2" roughness={0.38} />
          </mesh>
        </group>
      ))}
      {[-7.25, 7.25].map((x) => (
        <mesh key={x} position={[x, 1.75, -3.5]}>
          <boxGeometry args={[0.35, 3.5, 30]} />
          <meshStandardMaterial color="#F6F9FB" roughness={0.55} />
        </mesh>
      ))}
      <mesh position={[0, 2.5, -16.2]}>
        <planeGeometry args={[15, 5.2]} />
        <meshPhysicalMaterial
          color="#D5ECF0"
          emissive="#EAF6FA"
          emissiveIntensity={0.38}
          roughness={0.12}
          transparent
          opacity={0.72}
        />
      </mesh>
      <TriageReceptionIsland />
      {pathGeos.map((geo, i) => (
        <mesh key={i} geometry={geo}>
          <shaderMaterial
            ref={(el) => {
              pathMatRefs.current[i] = el;
            }}
            uniforms={pathUniforms[i]}
            vertexShader={CorridorLightShader.vertexShader}
            fragmentShader={CorridorLightShader.fragmentShader}
            transparent
            depthWrite={false}
          />
        </mesh>
      ))}
      {[
        [-3.4, 0, -5.2],
        [3.4, 0, -5.2],
      ].map(([x, y, z], i) => (
        <group key={i} position={[x, y, z]}>
          <mesh geometry={benchGeo} position={[0, 0.04, 0]}>
            <meshStandardMaterial color="#E5ECEF" roughness={0.4} metalness={0.08} />
          </mesh>
          <mesh position={[0, 0.45, 0]}>
            <cylinderGeometry args={[0.08, 0.11, 0.85, 12]} />
            <meshStandardMaterial color="#7C8587" roughness={0.8} />
          </mesh>
          <mesh position={[0, 1.25, 0]}>
            <sphereGeometry args={[0.72, 16, 14]} />
            <meshStandardMaterial color="#8FB5A9" roughness={0.75} />
          </mesh>
        </group>
      ))}
      {INTERIOR_SUITES.map((suite) => (
        <ClinicalSuitePortal
          key={suite.code}
          suite={suite}
          highlighted={selectedCode === suite.code}
        />
      ))}
    </group>
  );
};

const InteriorCameraRig: React.FC<{
  mode: InteriorViewMode;
  selectedDeptCode?: string;
}> = ({ mode, selectedDeptCode }) => {
  const { camera } = useThree();
  const targetPos = useRef(new THREE.Vector3(-1.4, 2.35, 9.4));
  const targetLook = useRef(new THREE.Vector3(0.4, 1.45, -3.5));
  const curLook = useRef(new THREE.Vector3(0.4, 1.45, -3.5));

  useFrame(({ clock }, delta) => {
    const reduced = liquidGlassStore.reducedMotion;
    const px = reduced ? 0 : liquidGlassStore.pointer.x;
    const py = reduced ? 0 : liquidGlassStore.pointer.y;

    if (mode === "workspace-departments") {
      const code = (selectedDeptCode || liquidGlassStore.selectedDeptCode).toUpperCase();
      const suite = INTERIOR_SUITES.find((s) => s.code === code) || INTERIOR_SUITES[0];
      targetPos.current.set(
        suite.cameraPosition[0] + px * 0.25,
        suite.cameraPosition[1] + py * 0.15,
        suite.cameraPosition[2]
      );
      targetLook.current.set(suite.lookAt[0], suite.lookAt[1], suite.lookAt[2]);
    } else if (mode === "workspace-overview") {
      const drift = reduced ? 0 : Math.sin(clock.getElapsedTime() * 0.22) * 1.4;
      targetPos.current.set(drift + px * 0.35, 2.6 + py * 0.15, 7.6);
      targetLook.current.set(0, 1.35, -3.2);
    } else if (mode === "ambient") {
      targetPos.current.set(px * 0.4, 3.1, 6.0);
      targetLook.current.set(0, 3.8, -8.0);
    } else {
      const p = liquidGlassStore.scrollProgress;
      if (p < 0.35) {
        const k = p / 0.35;
        targetPos.current.set(
          THREE.MathUtils.lerp(-1.35, -3.0, k) + px * 0.45,
          THREE.MathUtils.lerp(2.25, 1.95, k) + py * 0.2,
          THREE.MathUtils.lerp(9.6, 5.2, k)
        );
        targetLook.current.set(
          THREE.MathUtils.lerp(0.55, 0.2, k),
          THREE.MathUtils.lerp(1.45, 1.3, k),
          THREE.MathUtils.lerp(-2.8, 0.2, k)
        );
      } else {
        const suite =
          INTERIOR_SUITES.find((s) => s.code === (selectedDeptCode || liquidGlassStore.selectedDeptCode)) ||
          INTERIOR_SUITES[0];
        targetPos.current.set(
          suite.cameraPosition[0] + px * 0.3,
          suite.cameraPosition[1] + py * 0.15,
          suite.cameraPosition[2]
        );
        targetLook.current.set(suite.lookAt[0], suite.lookAt[1], suite.lookAt[2]);
      }
    }

    const damp = reduced ? 16 : 3.2;
    camera.position.x = THREE.MathUtils.damp(camera.position.x, targetPos.current.x, damp, delta);
    camera.position.y = THREE.MathUtils.damp(camera.position.y, targetPos.current.y, damp, delta);
    camera.position.z = THREE.MathUtils.damp(camera.position.z, targetPos.current.z, damp, delta);

    curLook.current.x = THREE.MathUtils.damp(curLook.current.x, targetLook.current.x, damp, delta);
    curLook.current.y = THREE.MathUtils.damp(curLook.current.y, targetLook.current.y, damp, delta);
    curLook.current.z = THREE.MathUtils.damp(curLook.current.z, targetLook.current.z, damp, delta);

    camera.lookAt(curLook.current);
  });

  return null;
};

export const HospitalInteriorScene: React.FC<{
  mode: InteriorViewMode;
  selectedDeptCode?: string;
}> = ({ mode, selectedDeptCode }) => {
  const skyUniforms = useMemo(
    () => ({
      uZenith: { value: new THREE.Color("#F8FAFC") },
      uHorizon: { value: new THREE.Color("#E1EFF4") },
    }),
    []
  );

  return (
    <>
      <StudioEnvSetup />
      <fog attach="fog" args={["#EEF5F8", 12, 34]} />

      <ambientLight intensity={0.72} color="#EAF6FA" />
      <hemisphereLight args={["#FFFFFF", "#D5DFE5", 0.58]} />
      <directionalLight position={[4, 9, 6]} intensity={1.15} color="#FFFBF4" />
      <pointLight position={[0, 2.4, 2.0]} intensity={0.95} distance={10} color="#80DDD5" />

      <mesh scale={[-1, 1, 1]}>
        <sphereGeometry args={[36, 24, 18]} />
        <shaderMaterial
          uniforms={skyUniforms}
          vertexShader={SkyDomeInteriorShader.vertexShader}
          fragmentShader={SkyDomeInteriorShader.fragmentShader}
          side={THREE.BackSide}
          depthWrite={false}
        />
      </mesh>

      <InteriorConciergeArchitecture activeDeptCode={selectedDeptCode} />
      <InteriorCameraRig mode={mode} selectedDeptCode={selectedDeptCode} />
    </>
  );
};
