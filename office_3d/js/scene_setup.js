/* Local CSS 3D room geometry; no remote assets, scripts, or live data calls. */
(() => {
  "use strict";

  const scene = document.getElementById("office-scene");
  const ornaments = document.getElementById("scene-ornaments");
  const status = document.getElementById("scene-status");

  const setFallback = () => {
    if (scene) {
      scene.dataset.sceneState = "fallback";
    }
    if (status) {
      status.textContent = "Efek 3D tidak tersedia; denah aksesibel tetap ditampilkan.";
    }
  };

  try {
    if (!scene || !ornaments || !status) {
      throw new Error("Elemen dasar ruang 3D tidak ditemukan.");
    }

    const surfaces = [
      ["room-wall", "room-wall-back"],
      ["room-wall", "room-wall-left"],
      ["room-floor", ""],
      ["room-light", ""],
    ];

    const fragment = document.createDocumentFragment();
    for (const [baseClass, variantClass] of surfaces) {
      const surface = document.createElement("div");
      surface.className = variantClass ? `${baseClass} ${variantClass}` : baseClass;
      surface.setAttribute("aria-hidden", "true");
      fragment.append(surface);
    }
    ornaments.replaceChildren(fragment);
    scene.dataset.sceneState = "ready";
    status.textContent = "Denah CSS 3D siap · tanpa data operasional live.";
  } catch (error) {
    setFallback();
    console.error("Office 3D menggunakan denah fallback:", error);
  }
})();
