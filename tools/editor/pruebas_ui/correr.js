/* Pruebas de interfaz. Uso: node tools/editor/pruebas_ui/correr.js [texto del nombre]
   Necesita Node 22 o posterior, Microsoft Edge y LaTeX. No toca ningún proyecto del usuario: ver arnes.js. */
'use strict';
const { entorno } = require('./arnes.js');

(async () => {
  const filtro = process.argv[2] || '';
  const casos = [...require('./fallos.js'), ...require('./jornadas.js'), ...require('./mejoras.js')].filter(([n]) => n.includes(filtro));
  let mal = 0;
  for (const [nombre, f, opciones] of casos) {
    let e = null;
    const t = Date.now();
    try {
      e = await entorno(opciones);
      const nav = await e.navegador(), b = await nav.pestana(e.url);
      await f(b, e, nav);
      if (b.errores.length) throw new Error('Excepción en la página: ' + b.errores.join(' | ').slice(0, 500));
      console.log(`pasa   ${nombre} (${((Date.now() - t) / 1000).toFixed(1)} s)`);
    } catch (x) {
      mal++;
      console.log(`FALLA  ${nombre}: ${String(x.message || x).replace(/\s+/g, ' ').slice(0, 400)}`);
    } finally { if (e) await e.cerrar(); }
  }
  console.log(`${casos.length - mal} pasan, ${mal} fallan`);
  process.exit(mal || !casos.length ? 1 : 0);
})();
