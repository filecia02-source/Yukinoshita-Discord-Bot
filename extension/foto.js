// Alamat foto ukuran asli. Dipakai ambil.js dan background.js.
globalThis.kyouPhoto = {
  original(url) {
    // bilibili: foto produk ada di /bfs/mall/, sisanya video dan foto profil. Tulisan sesudah @ hanya ukuran kecilnya.
    if (/^https:\/\/\w+\.hdslb\.com\//.test(url)) return url.includes("/bfs/mall/") ? url.split("@")[0] : "";
    // Amazon: "81abc._SY466_.jpg" adalah versi kecil dari "81abc.jpg".
    if (/^https:\/\/[\w-]+\.(media|ssl-images)-amazon\.com\/images\//.test(url)) return url.replace(/\._[^/]*_(?=\.\w+$)/, "");
    return url;
  },
};
if (typeof module !== "undefined") module.exports = globalThis.kyouPhoto;
