let loaderPromise = null;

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
