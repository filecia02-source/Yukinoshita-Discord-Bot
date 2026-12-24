// Barcode (JAN/EAN/UPC) produk. Dipakai halaman Cari foto dan ambil.js. Tidak menyentuh halaman.
globalThis.kyouBarcode = (() => {
  // Digit terakhir adalah angka pemeriksa, jadi salah ketik atau nomor internal toko ketahuan.
  const valid = (code) => {
    if (!/^(\d{8}|\d{12,14})$/.test(code)) return false;
    const digits = [...code].reverse().map(Number);
    return digits.reduce((sum, d, n) => sum + d * (n % 2 ? 3 : 1), 0) % 10 === 0;
  };
  // "Barcode: 4537807180018" -> "4537807180018"
  const read = (text) => {
    const code = text.match(/barcode\s*:?\s*(\d{8,14})(?!\d)/i)?.[1] || "";
    return valid(code) ? code : "";
  };
  // UPC 12 angka sama dengan EAN 13 angka yang diawali 0.
  const plain = (code) => String(code).replace(/^0+/, "");
  const same = (a, b) => Boolean(a && b) && plain(a) === plain(b);
  const inText = (code, text) => valid(code) && new RegExp(`(?<!\\d)0*${plain(code)}(?!\\d)`).test(text);
  return { valid, read, same, inText };
})();
if (typeof module !== "undefined") module.exports = globalThis.kyouBarcode;
