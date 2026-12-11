import { CARD_BASE_THICKNESS, cardMaterials } from "./stage3d.js";

let loaderPromise = null;
let cardPromise = null;

async function gltfLoader() {
  if (!loaderPromise) {
    loaderPromise = import("./vendor/addons/loaders/GLTFLoader.js").then(
      (module) => module.GLTFLoader
    );
  }
  return loaderPromise;
}

export async function loadGLTF(url) {
  const Loader = await gltfLoader();
  return new Loader().loadAsync(url);
}

export async function loadCardTemplate(url = "./shared/card.glb") {
  if (!cardPromise) {
    cardPromise = loadGLTF(url).then((gltf) => {
      const root = gltf.scene.getObjectByName("card") || gltf.scene;
      root.traverse((object) => {
        if (!object.isMesh) return;
        object.castShadow = true;
        object.receiveShadow = true;
      });
      return { root, animations: gltf.animations };
    });
  }
  return cardPromise;
}

function materialFor(source, tone) {
  const materials = cardMaterials(tone);
  const name = String(source && source.name ? source.name : "").toLowerCase();
  if (name.includes("face") || name.includes("top")) return materials[2];
  if (name.includes("back") || name.includes("bottom")) return materials[3];
  return materials[0];
}

export function cardFromTemplate(template, tone, thickness) {
  const root = template.root || template;
  const card = root.clone(true);
  card.scale.y = thickness / CARD_BASE_THICKNESS;
  card.traverse((object) => {
    if (!object.isMesh) return;
    object.castShadow = true;
    object.receiveShadow = true;
    if (Array.isArray(object.material)) {
      object.material = object.material.map((material) => materialFor(material, tone));
    } else {
      object.material = materialFor(object.material, tone);
    }
  });

  return card;
}
