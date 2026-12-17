"use client";

import React, { forwardRef, useEffect, useImperativeHandle, useMemo, useRef } from "react";
import * as THREE from "three";
import { Canvas, useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import { ContactShadows, Grid, Line, OrbitControls, Sky } from "@react-three/drei";
import {
  DOOR_FRAME_MATERIAL,
  DOOR_LEAF_MATERIAL,
  MM_TO_M,
  WINDOW_FRAME_MATERIAL,
  WINDOW_GLASS_MATERIAL,
  cbmToThree,
  computeModelBounds3D,
  createEmptyScene3DCache,
  disposeScene3DCache,
  updateScene3DCache,
  type Scene3DCache,
} from "@archon/engine-3d";
import { useStudioStore, type CameraPreset, type FloorDisplayMode } from "@/lib/studio-store";

type OrbitControlsHandle = React.ComponentRef<typeof OrbitControls>;

export interface Viewport3DHandle {
  exportPngDataUrl: () => string | null;
  zoomToFit: () => void;
}

function computeSunPosition(sunHour: number, trueNorthDeg: number): [number, number, number] {
  // Solar arc from 06:00 (east) through 12:30 (high south) to 19:00 (west)
  const t = (sunHour - 6) / 13;
  const elev = Math.max(0.14, Math.sin(Math.max(0.05, Math.min(0.95, t)) * Math.PI) * 1.15);
  const azim = Math.PI * (0.15 + 0.7 * t) + (trueNorthDeg * Math.PI) / 180;
  const r = 45;
  return [
    Math.cos(elev) * Math.cos(azim) * r,
    Math.sin(elev) * r,
    Math.cos(elev) * Math.sin(azim) * r,
  ];
}

function CameraRig({
  controlsRef,
}: {
  controlsRef: React.RefObject<OrbitControlsHandle | null>;
}): null {
  const { camera } = useThree();
  const model = useStudioStore((s) => s.model);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const cameraPreset = useStudioStore((s) => s.cameraPreset);
  const cameraFitTick = useStudioStore((s) => s.cameraFitTick);
  const keysPressed = useRef(new Set<string>());

  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (cameraPreset !== "walk") return;
      if (["KeyW", "KeyA", "KeyS", "KeyD", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.code)) {
        keysPressed.current.add(e.code);
      }
    };
    const up = (e: KeyboardEvent) => {
      keysPressed.current.delete(e.code);
    };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
    };
  }, [cameraPreset]);

  // Apply camera presets & fit-to-bounds
  useEffect(() => {
    if (!model) return;
    const bounds = computeModelBounds3D(model);
    const [cx, cy, cz] = bounds.center;
    const dist = Math.max(10, bounds.radius * 2.1);

    if (cameraPreset === "top") {
      camera.position.set(cx, cy + dist * 1.3, cz + 0.01);
      controlsRef.current?.target.set(cx, cy, cz);
    } else if (cameraPreset === "front") {
      camera.position.set(cx, cy + bounds.size[1] * 0.35, cz + dist);
      controlsRef.current?.target.set(cx, cy, cz);
    } else if (cameraPreset === "side") {
      camera.position.set(cx + dist, cy + bounds.size[1] * 0.35, cz);
      controlsRef.current?.target.set(cx, cy, cz);
    } else if (cameraPreset === "walk") {
      const lv = activeLevelId ? model.levels[activeLevelId] : undefined;
      const eyeY = (lv?.elevation_mm ?? 0) * MM_TO_M + 1.65;
      camera.position.set(cx, eyeY, cz + Math.max(3, bounds.size[2] * 0.35));
      controlsRef.current?.target.set(cx, eyeY, cz);
    } else {
      camera.position.set(cx + dist * 0.72, cy + dist * 0.62, cz + dist * 0.78);
      controlsRef.current?.target.set(cx, cy, cz);
    }
    controlsRef.current?.update();
  }, [model?.model_id, cameraPreset, cameraFitTick, activeLevelId, camera, controlsRef]);

  // First-person walkthrough movement (WASD / Arrows) at constant eye height
  useFrame((_, delta) => {
    if (cameraPreset !== "walk" || keysPressed.current.size === 0 || !controlsRef.current) return;
    const speed = 4.5 * Math.min(delta, 0.1);
    const forward = new THREE.Vector3();
    camera.getWorldDirection(forward);
    forward.y = 0;
    if (forward.lengthSq() > 0) forward.normalize();
    const right = new THREE.Vector3().crossVectors(forward, new THREE.Vector3(0, 1, 0)).normalize();

    const move = new THREE.Vector3();
    if (keysPressed.current.has("KeyW") || keysPressed.current.has("ArrowUp")) move.add(forward);
    if (keysPressed.current.has("KeyS") || keysPressed.current.has("ArrowDown")) move.sub(forward);
    if (keysPressed.current.has("KeyD") || keysPressed.current.has("ArrowRight")) move.add(right);
    if (keysPressed.current.has("KeyA") || keysPressed.current.has("ArrowLeft")) move.sub(right);

    if (move.lengthSq() > 0) {
      move.normalize().multiplyScalar(speed);
      camera.position.add(move);
      controlsRef.current.target.add(move);
      controlsRef.current.update();
    }
  });

  return null;
}

function BuildingScene3D({
  controlsRef,
  onStats,
}: {
  controlsRef: React.RefObject<OrbitControlsHandle | null>;
  onStats: (stats: { rebuilt: number; reused: number; removed: number; elapsedMs: number }) => void;
}): React.ReactElement | null {
  const model = useStudioStore((s) => s.model);
  const derived = useStudioStore((s) => s.derived);
  const validationIssues = useStudioStore((s) => s.validationIssues);
  const activeLevelId = useStudioStore((s) => s.activeLevelId);
  const selectedIds = useStudioStore((s) => s.selectedIds);
  const setSelectedIds = useStudioStore((s) => s.setSelectedIds);
  const floorDisplayMode = useStudioStore((s) => s.floorDisplayMode);
  const showCeilings3D = useStudioStore((s) => s.showCeilings3D);
  const showRoofs3D = useStudioStore((s) => s.showRoofs3D);
  const showFurniture3D = useStudioStore((s) => s.showFurniture3D);
  const sunHour = useStudioStore((s) => s.sunHour);
  const editorTheme = useStudioStore((s) => s.editorTheme);

  const cacheRef = useRef<Scene3DCache>(createEmptyScene3DCache());

  const sceneResult = useMemo(() => {
    if (!model) return null;
    const res = updateScene3DCache(cacheRef.current, model, derived?.rooms ?? {});
    cacheRef.current = res.cache;
    return res;
  }, [model, derived]);

  useEffect(() => {
    if (sceneResult) {
      onStats(sceneResult.stats);
    }
  }, [sceneResult, onStats]);

  useEffect(() => {
    return () => {
      disposeScene3DCache(cacheRef.current);
      cacheRef.current = createEmptyScene3DCache();
    };
  }, []);

  const invalidIds = useMemo(
    () => new Set(validationIssues.filter((i) => i.severity === "error").map((i) => i.entity_id)),
    [validationIssues]
  );

  if (!model || !sceneResult) return null;
  const { cache } = sceneResult;

  const activeLevelIndex = activeLevelId ? (model.levels[activeLevelId]?.index ?? 0) : 0;
  const isLevelVisible = (levelId: string): boolean => {
    if (floorDisplayMode === "all") return true;
    const lv = model.levels[levelId];
    if (!lv) return false;
    if (floorDisplayMode === "active_only") return levelId === activeLevelId;
    return lv.index <= activeLevelIndex;
  };

  const handleSelect = (e: ThreeEvent<MouseEvent>, id: string) => {
    e.stopPropagation();
    if (e.shiftKey) {
      setSelectedIds(Array.from(new Set([...selectedIds, id])));
    } else {
      setSelectedIds([id]);
    }
  };

  const bounds = computeModelBounds3D(model);
  const sunPos = computeSunPosition(sunHour, model.site.true_north_deg);

  const plotOutline = model.site.plot.boundary.outer.map((p) => cbmToThree(p.x, p.y, 15));
  if (plotOutline.length >= 3) plotOutline.push(plotOutline[0]!);

  const buildableOutline = (derived?.plot.buildable_outer_ring ?? []).map((p) =>
    cbmToThree(p[0] ?? 0, p[1] ?? 0, 20)
  );
  if (buildableOutline.length >= 3) buildableOutline.push(buildableOutline[0]!);

  return (
    <>
      <color attach="background" args={[editorTheme === "dark" ? "#0b1120" : "#e2e8f0"]} />
      {editorTheme === "light" && (
        <Sky sunPosition={sunPos} turbidity={6} rayleigh={1.4} mieCoefficient={0.005} />
      )}

      {/* Architectural Lighting Rig */}
      <hemisphereLight args={["#dbeafe", "#475569", editorTheme === "dark" ? 0.55 : 0.75]} />
      <ambientLight intensity={0.25} />
      <directionalLight
        position={[bounds.center[0] + sunPos[0], sunPos[1], bounds.center[2] + sunPos[2]]}
        intensity={1.75}
        castShadow
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
        shadow-camera-near={1}
        shadow-camera-far={160}
        shadow-camera-left={-35}
        shadow-camera-right={35}
        shadow-camera-top={35}
        shadow-camera-bottom={-35}
        shadow-bias={-0.0004}
      />

      {/* Ground Site Plane, Grid & Plot Envelopes */}
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[bounds.center[0], -0.02, bounds.center[2]]}
        receiveShadow
        onClick={(e) => {
          e.stopPropagation();
          setSelectedIds([]);
        }}
      >
        <planeGeometry args={[200, 200]} />
        <meshStandardMaterial
          color={editorTheme === "dark" ? "#0f172a" : "#cbd5e1"}
          roughness={0.95}
          metalness={0.0}
        />
      </mesh>
      <Grid
        position={[bounds.center[0], 0.002, bounds.center[2]]}
        args={[120, 120]}
        cellSize={1}
        cellThickness={0.5}
        cellColor={editorTheme === "dark" ? "#1e293b" : "#94a3b8"}
        sectionSize={5}
        sectionThickness={1}
        sectionColor={editorTheme === "dark" ? "#334155" : "#64748b"}
        fadeDistance={75}
      />
      <ContactShadows
        position={[bounds.center[0], 0.005, bounds.center[2]]}
        opacity={0.38}
        scale={60}
        blur={1.8}
        far={15}
      />

      {plotOutline.length >= 4 && <Line points={plotOutline} color="#94a3b8" lineWidth={1.5} />}
      {buildableOutline.length >= 4 && (
        <Line points={buildableOutline} color="#3b82f6" lineWidth={1.2} dashed dashSize={0.5} gapSize={0.35} />
      )}

      {/* 1. Parametric Walls with Real Door/Window Cutouts */}
      {Array.from(cache.walls.values()).map((entry) => {
        if (!isLevelVisible(entry.mesh.levelId)) return null;
        const selected = selectedIds.includes(entry.mesh.wallId);
        const invalid = invalidIds.has(entry.mesh.wallId);
        return (
          <mesh
            key={entry.mesh.wallId}
            geometry={entry.mesh.geometry}
            position={entry.mesh.position}
            rotation={[0, entry.mesh.rotationY, 0]}
            castShadow
            receiveShadow
            onClick={(e) => handleSelect(e, entry.mesh.wallId)}
          >
            <meshStandardMaterial
              color={invalid ? "#ef4444" : selected ? "#3b82f6" : entry.material.color}
              roughness={entry.material.roughness}
              metalness={entry.material.metalness}
            />
          </mesh>
        );
      })}

      {/* 2. Parametric Doors & Windows */}
      {Array.from(cache.openings.values()).map((entry) => {
        if (!isLevelVisible(entry.data.levelId)) return null;
        const selected = selectedIds.includes(entry.data.id);
        return (
          <group
            key={entry.data.id}
            position={entry.data.position}
            rotation={[0, entry.data.rotationY, 0]}
            onClick={(e) => handleSelect(e, entry.data.id)}
          >
            {entry.data.parts.map((part) => {
              const mat =
                part.materialRole === "glass"
                  ? WINDOW_GLASS_MATERIAL
                  : part.materialRole === "leaf"
                    ? DOOR_LEAF_MATERIAL
                    : entry.data.entityKind === "door"
                      ? DOOR_FRAME_MATERIAL
                      : WINDOW_FRAME_MATERIAL;
              return (
                <mesh
                  key={part.key}
                  position={part.position}
                  rotation={[0, part.rotationY ?? 0, 0]}
                  castShadow={part.materialRole !== "glass"}
                  receiveShadow
                >
                  <boxGeometry args={part.size} />
                  <meshStandardMaterial
                    color={selected ? "#3b82f6" : mat.color}
                    roughness={mat.roughness}
                    metalness={mat.metalness}
                    transparent={Boolean(mat.transparent)}
                    opacity={mat.opacity ?? 1}
                  />
                </mesh>
              );
            })}
          </group>
        );
      })}

      {/* 3. Derived Room Floors & Optional Ceilings */}
      {Array.from(cache.rooms.values()).map((entry) => {
        if (!isLevelVisible(entry.levelId)) return null;
        const selected = selectedIds.includes(entry.roomId);
        return (
          <group key={entry.roomId}>
            <mesh
              geometry={entry.floorGeometry}
              receiveShadow
              onClick={(e) => handleSelect(e, entry.roomId)}
            >
              <meshStandardMaterial
                color={selected ? "#60a5fa" : entry.floorMaterial.color}
                roughness={entry.floorMaterial.roughness}
                metalness={entry.floorMaterial.metalness}
              />
            </mesh>
            {showCeilings3D && (
              <mesh geometry={entry.ceilingGeometry} castShadow receiveShadow>
                <meshStandardMaterial
                  color={entry.ceilingMaterial.color}
                  roughness={entry.ceilingMaterial.roughness}
                  metalness={entry.ceilingMaterial.metalness}
                />
              </mesh>
            )}
          </group>
        );
      })}

      {/* 4. Explicit Slabs */}
      {Array.from(cache.slabs.values()).map((entry) => {
        if (!isLevelVisible(entry.levelId)) return null;
        if (entry.kind === "ceiling" && !showCeilings3D) return null;
        const selected = selectedIds.includes(entry.slabId);
        return (
          <mesh
            key={entry.slabId}
            geometry={entry.geometry}
            castShadow
            receiveShadow
            onClick={(e) => handleSelect(e, entry.slabId)}
          >
            <meshStandardMaterial
              color={selected ? "#3b82f6" : entry.material.color}
              roughness={entry.material.roughness}
              metalness={entry.material.metalness}
            />
          </mesh>
        );
      })}

      {/* 5. Parametric Roofs (Flat / Shed / Gable / Hip) */}
      {showRoofs3D &&
        Array.from(cache.roofs.values()).map((entry) => {
          if (!isLevelVisible(entry.levelId)) return null;
          const selected = selectedIds.includes(entry.roofId);
          return (
            <mesh
              key={entry.roofId}
              geometry={entry.geometry}
              castShadow
              receiveShadow
              onClick={(e) => handleSelect(e, entry.roofId)}
            >
              <meshStandardMaterial
                color={selected ? "#3b82f6" : entry.material.color}
                roughness={entry.material.roughness}
                metalness={entry.material.metalness}
                side={THREE.DoubleSide}
              />
            </mesh>
          );
        })}

      {/* 6. Parametric Multi-Floor Staircases */}
      {Array.from(cache.stairs.values()).map((entry) => {
        if (!isLevelVisible(entry.data.baseLevelId)) return null;
        const selected = selectedIds.includes(entry.data.id);
        return (
          <group key={entry.data.id} onClick={(e) => handleSelect(e, entry.data.id)}>
            {entry.data.steps.map((step) => (
              <mesh
                key={step.key}
                position={step.position}
                rotation={[0, step.rotationY, 0]}
                castShadow
                receiveShadow
              >
                <boxGeometry args={step.size} />
                <meshStandardMaterial
                  color={selected ? "#3b82f6" : "#9C7A54"}
                  roughness={0.62}
                  metalness={0.04}
                />
              </mesh>
            ))}
          </group>
        );
      })}

      {/* 7. Parametric Architectural Furniture */}
      {showFurniture3D &&
        Array.from(cache.furniture.values()).map((entry) => {
          if (!isLevelVisible(entry.data.levelId)) return null;
          const selected = selectedIds.includes(entry.data.id);
          return (
            <group
              key={entry.data.id}
              position={entry.data.position}
              rotation={[0, entry.data.rotationY, 0]}
              onClick={(e) => handleSelect(e, entry.data.id)}
            >
              {entry.data.parts.map((part) => (
                <mesh key={part.key} position={part.position} castShadow receiveShadow>
                  <boxGeometry args={part.size} />
                  <meshStandardMaterial
                    color={selected ? "#3b82f6" : part.color}
                    roughness={part.roughness}
                    metalness={part.metalness}
                  />
                </mesh>
              ))}
            </group>
          );
        })}

      <OrbitControls
        ref={controlsRef}
        makeDefault
        enableDamping
        dampingFactor={0.08}
        maxPolarAngle={Math.PI * 0.495}
        minDistance={1.5}
        maxDistance={120}
      />
      <CameraRig controlsRef={controlsRef} />
    </>
  );
}

export const Viewport3D = forwardRef<Viewport3DHandle>(function Viewport3D(_, ref) {
  const containerRef = useRef<HTMLDivElement>(null);
  const controlsRef = useRef<OrbitControlsHandle | null>(null);
  const [stats, setStats] = React.useState({ rebuilt: 0, reused: 0, removed: 0, elapsedMs: 0 });

  const cameraPreset = useStudioStore((s) => s.cameraPreset);
  const setCameraPreset = useStudioStore((s) => s.setCameraPreset);
  const triggerCameraFit = useStudioStore((s) => s.triggerCameraFit);
  const floorDisplayMode = useStudioStore((s) => s.floorDisplayMode);
  const setFloorDisplayMode = useStudioStore((s) => s.setFloorDisplayMode);
  const showRoofs3D = useStudioStore((s) => s.showRoofs3D);
  const toggleRoofs3D = useStudioStore((s) => s.toggleRoofs3D);
  const showCeilings3D = useStudioStore((s) => s.showCeilings3D);
  const toggleCeilings3D = useStudioStore((s) => s.toggleCeilings3D);
  const showFurniture3D = useStudioStore((s) => s.showFurniture3D);
  const toggleFurniture3D = useStudioStore((s) => s.toggleFurniture3D);
  const sunHour = useStudioStore((s) => s.sunHour);
  const setSunHour = useStudioStore((s) => s.setSunHour);

  useImperativeHandle(ref, () => ({
    exportPngDataUrl: () => {
      const canvas = containerRef.current?.querySelector("canvas");
      return canvas ? canvas.toDataURL("image/png") : null;
    },
    zoomToFit: () => triggerCameraFit(),
  }));

  const presets: Array<{ id: CameraPreset; label: string }> = [
    { id: "perspective", label: "Orbit" },
    { id: "top", label: "Top" },
    { id: "front", label: "Front" },
    { id: "side", label: "Side" },
    { id: "walk", label: "Walk (WASD)" },
  ];

  const floorModes: Array<{ id: FloorDisplayMode; label: string }> = [
    { id: "all", label: "All Floors" },
    { id: "up_to_active", label: "≤ Active" },
    { id: "active_only", label: "Active Only" },
  ];

  return (
    <div ref={containerRef} className="relative h-full w-full overflow-hidden bg-slate-950">
      <Canvas
        shadows
        dpr={[1, 2]}
        camera={{ fov: 45, near: 0.1, far: 400, position: [18, 14, 18] }}
        gl={{ preserveDrawingBuffer: true, antialias: true }}
      >
        <BuildingScene3D controlsRef={controlsRef} onStats={setStats} />
      </Canvas>

      {/* Compact 3D Camera & Cutaway HUD */}
      <div className="pointer-events-auto absolute left-3 top-3 flex flex-wrap items-center gap-1.5 rounded-md border border-slate-700/80 bg-slate-900/90 px-2 py-1.5 text-[11px] text-slate-200 backdrop-blur">
        {presets.map((p) => (
          <button
            key={p.id}
            type="button"
            onClick={() => setCameraPreset(p.id)}
            className={`rounded px-2 py-0.5 font-medium ${
              cameraPreset === p.id ? "bg-blue-600 text-white" : "hover:bg-slate-800"
            }`}
          >
            {p.label}
          </button>
        ))}

        <span className="mx-0.5 h-3.5 w-px bg-slate-700" />

        {floorModes.map((fm) => (
          <button
            key={fm.id}
            type="button"
            onClick={() => setFloorDisplayMode(fm.id)}
            className={`rounded px-2 py-0.5 ${
              floorDisplayMode === fm.id ? "bg-slate-700 text-blue-300" : "hover:bg-slate-800"
            }`}
          >
            {fm.label}
          </button>
        ))}

        <span className="mx-0.5 h-3.5 w-px bg-slate-700" />

        <button
          type="button"
          onClick={toggleRoofs3D}
          className={`rounded px-1.5 py-0.5 ${showRoofs3D ? "text-blue-300" : "opacity-50"}`}
        >
          Roofs
        </button>
        <button
          type="button"
          onClick={toggleCeilings3D}
          className={`rounded px-1.5 py-0.5 ${showCeilings3D ? "text-blue-300" : "opacity-50"}`}
        >
          Ceilings
        </button>
        <button
          type="button"
          onClick={toggleFurniture3D}
          className={`rounded px-1.5 py-0.5 ${showFurniture3D ? "text-blue-300" : "opacity-50"}`}
        >
          Furniture
        </button>
      </div>

      {/* Sun Time & Incremental Mesh Telemetry */}
      <div className="pointer-events-auto absolute bottom-3 left-3 flex items-center gap-3 rounded-md border border-slate-700/80 bg-slate-900/90 px-2.5 py-1.5 font-mono text-[11px] text-slate-300 backdrop-blur">
        <label className="flex items-center gap-2">
          <span>Sun {String(Math.floor(sunHour)).padStart(2, "0")}:{sunHour % 1 >= 0.5 ? "30" : "00"}</span>
          <input
            type="range"
            min={6}
            max={19}
            step={0.5}
            value={sunHour}
            onChange={(e) => setSunHour(Number(e.target.value))}
            className="h-1.5 w-24 accent-amber-400"
          />
        </label>
        <span className="opacity-70">
          3D Sync: {stats.rebuilt} built · {stats.reused} cached · {stats.elapsedMs.toFixed(1)} ms
        </span>
      </div>
    </div>
  );
});
