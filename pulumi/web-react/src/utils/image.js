// Lê uma imagem escolhida pelo usuário e reduz para no máximo `maxSize` px no maior lado,
// em JPEG. Mantém o upload pequeno (a API aceita até 5 MB por foto).

const MAX_ORIGINAL_BYTES = 20 * 1024 * 1024;

const readAsDataUrl = (file) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("Não foi possível ler a imagem."));
    reader.readAsDataURL(file);
  });

const loadImage = (src) =>
  new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Arquivo de imagem inválido."));
    img.src = src;
  });

export async function prepareImage(file, { maxSize = 1600, quality = 0.82 } = {}) {
  if (!file) return "";
  if (!file.type?.startsWith("image/")) throw new Error("Escolha um arquivo de imagem.");
  if (file.size > MAX_ORIGINAL_BYTES) throw new Error("A imagem deve ter no máximo 20 MB.");

  const original = await readAsDataUrl(file);
  if (file.type === "image/gif") return original; // não redimensiona GIF (perderia a animação)

  const img = await loadImage(original);
  const scale = Math.min(1, maxSize / Math.max(img.naturalWidth, img.naturalHeight));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
  canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", quality);
}
