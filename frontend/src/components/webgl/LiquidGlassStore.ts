export interface InteriorSuiteConfig {
  code: string;
  name: string;
  bayLabel: string;
  doorPosition: [number, number, number];
  doorRotationY: number;
  cameraPosition: [number, number, number];
  lookAt: [number, number, number];
  accentHex: string;
}

export const INTERIOR_SUITES: InteriorSuiteConfig[] = [
  {
    code: "GEN",
    name: "General Medicine",
    bayLabel: "West Glazed Gallery · Bay A1",
    doorPosition: [-6.8, 0, -4.5],
    doorRotationY: Math.PI / 2,
    cameraPosition: [-2.2, 2.05, -2.8],
    lookAt: [-6.8, 1.5, -4.5],
    accentHex: "#075E63",
  },
  {
    code: "EMG",
    name: "Emergency Medicine",
    bayLabel: "East Rapid Resuscitation Portal · Bay E1",
    doorPosition: [6.8, 0, -1.2],
    doorRotationY: -Math.PI / 2,
    cameraPosition: [1.8, 2.05, 0.5],
    lookAt: [6.8, 1.5, -1.2],
    accentHex: "#B91C1C",
  },
  {
    code: "CAR",
    name: "Cardiology",
    bayLabel: "East Clinical Gallery · Bay C2",
    doorPosition: [6.8, 0, -8.5],
    doorRotationY: -Math.PI / 2,
    cameraPosition: [2.0, 2.05, -6.8],
    lookAt: [6.8, 1.5, -8.5],
    accentHex: "#075E63",
  },
  {
    code: "NEU",
    name: "Neurology",
    bayLabel: "North Vaulted Suite · Bay N3",
    doorPosition: [3.4, 0, -14.8],
    doorRotationY: 0,
    cameraPosition: [1.6, 2.15, -9.8],
    lookAt: [3.4, 1.55, -14.8],
    accentHex: "#075E63",
  },
  {
    code: "PED",
    name: "Pediatrics",
    bayLabel: "West Courtyard Suite · Bay P1",
    doorPosition: [-6.8, 0, 2.6],
    doorRotationY: Math.PI / 2,
    cameraPosition: [-1.8, 2.0, 4.2],
    lookAt: [-6.8, 1.5, 2.6],
    accentHex: "#075E63",
  },
  {
    code: "ORT",
    name: "Orthopedics",
    bayLabel: "North-West Gallery · Bay O2",
    doorPosition: [-3.4, 0, -14.8],
    doorRotationY: 0,
    cameraPosition: [-1.8, 2.15, -9.8],
    lookAt: [-3.4, 1.55, -14.8],
    accentHex: "#075E63",
  },
  {
    code: "PUL",
    name: "Pulmonology",
    bayLabel: "South-East Atrium · Bay L2",
    doorPosition: [6.8, 0, 5.2],
    doorRotationY: -Math.PI / 2,
    cameraPosition: [1.8, 2.0, 6.4],
    lookAt: [6.8, 1.5, 5.2],
    accentHex: "#075E63",
  },
  {
    code: "ENT",
    name: "ENT",
    bayLabel: "West Clinical Suite · Bay T2",
    doorPosition: [-6.8, 0, -10.8],
    doorRotationY: Math.PI / 2,
    cameraPosition: [-2.0, 2.05, -8.8],
    lookAt: [-6.8, 1.5, -10.8],
    accentHex: "#075E63",
  },
];

export type InteriorStationKey = "atrium" | "triage" | "corridor" | "command";

type Listener = () => void;

class LiquidGlassStore {
  scrollProgress = 0;
  scrolledCompact = false;
  activeStation: InteriorStationKey = "atrium";
  selectedDeptCode: string = "GEN";
  pointer = { x: 0, y: 0 };
  reducedMotion = false;
  webglSupported = true;

  private listeners = new Set<Listener>();

  subscribe(fn: Listener) {
    this.listeners.add(fn);
    return () => {
      this.listeners.delete(fn);
    };
  }

  private emit() {
    this.listeners.forEach((fn) => fn());
  }

  setScrollProgress(p: number) {
    const clamped = Math.max(0, Math.min(1, p));
    this.scrollProgress = clamped;
    const compact = clamped > 0.04;
    const nextStation: InteriorStationKey =
      clamped < 0.22
        ? "atrium"
        : clamped < 0.48
          ? "triage"
          : clamped < 0.78
            ? "corridor"
            : "command";

    if (compact !== this.scrolledCompact || nextStation !== this.activeStation) {
      this.scrolledCompact = compact;
      this.activeStation = nextStation;
      this.emit();
    }
  }

  setStation(station: InteriorStationKey) {
    if (station !== this.activeStation) {
      this.activeStation = station;
      this.emit();
    }
  }

  setSelectedDepartment(code: string) {
    const norm = code.toUpperCase();
    if (norm !== this.selectedDeptCode) {
      this.selectedDeptCode = norm;
      this.emit();
    }
  }

  setPointer(nx: number, ny: number) {
    this.pointer.x = nx;
    this.pointer.y = ny;
  }

  setReducedMotion(val: boolean) {
    if (val !== this.reducedMotion) {
      this.reducedMotion = val;
      if (typeof document !== "undefined") {
        document.documentElement.setAttribute("data-reduced-motion", val ? "true" : "false");
      }
      this.emit();
    }
  }

  setWebGLSupported(supported: boolean) {
    if (supported !== this.webglSupported) {
      this.webglSupported = supported;
      this.emit();
    }
  }
}

export const liquidGlassStore = new LiquidGlassStore();
