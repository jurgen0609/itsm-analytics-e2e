// Propósito : fija las reglas de ESLint para el JavaScript del prototipo, que corre en el navegador.
// Entradas  : ninguna; verificar.py la encuentra en la carpeta del prototipo y la pasa con --config.
// Salidas   : la configuración plana que ESLint aplica a los módulos .js del prototipo.
// Ejecución : la lee ESLint en cada corrida; no tiene efectos.

// Mismas reglas que la base de code-toolkit; solo cambian los globales, que son los del navegador.
const GLOBALES_NAVEGADOR = {
  console: "readonly",
  document: "readonly",
  fetch: "readonly",
  location: "readonly",
  URLSearchParams: "readonly",
  window: "readonly",
};

// Las reglas de eslint:recommended que detectan errores de lógica.
const REGLAS_RECOMENDADAS = {
  "constructor-super": "error",
  "for-direction": "error",
  "getter-return": "error",
  "no-async-promise-executor": "error",
  "no-case-declarations": "error",
  "no-class-assign": "error",
  "no-compare-neg-zero": "error",
  "no-cond-assign": "error",
  "no-const-assign": "error",
  "no-constant-binary-expression": "error",
  "no-constant-condition": "error",
  "no-control-regex": "error",
  "no-debugger": "error",
  "no-delete-var": "error",
  "no-dupe-args": "error",
  "no-dupe-class-members": "error",
  "no-dupe-else-if": "error",
  "no-dupe-keys": "error",
  "no-duplicate-case": "error",
  "no-empty": "error",
  "no-empty-character-class": "error",
  "no-empty-pattern": "error",
  "no-ex-assign": "error",
  "no-extra-boolean-cast": "error",
  "no-fallthrough": "error",
  "no-func-assign": "error",
  "no-global-assign": "error",
  "no-import-assign": "error",
  "no-invalid-regexp": "error",
  "no-irregular-whitespace": "error",
  "no-loss-of-precision": "error",
  "no-misleading-character-class": "error",
  "no-new-native-nonconstructor": "error",
  "no-obj-calls": "error",
  "no-prototype-builtins": "error",
  "no-redeclare": "error",
  "no-regex-spaces": "error",
  "no-self-assign": "error",
  "no-setter-return": "error",
  "no-shadow-restricted-names": "error",
  "no-sparse-arrays": "error",
  "no-this-before-super": "error",
  "no-undef": "error",
  "no-unexpected-multiline": "error",
  "no-unreachable": "error",
  "no-unsafe-finally": "error",
  "no-unsafe-negation": "error",
  "no-unsafe-optional-chaining": "error",
  "no-unused-labels": "error",
  "no-unused-private-class-members": "error",
  "no-unused-vars": "error",
  "no-useless-backreference": "error",
  "no-useless-catch": "error",
  "no-useless-escape": "error",
  "no-with": "error",
  "require-yield": "error",
  "use-isnan": "error",
  "valid-typeof": "error",
};

// Las que concretan el núcleo de estilo-codigo: responsabilidad única, sin var, igualdad estricta.
const REGLAS_DEL_NUCLEO = {
  complexity: ["error", 10],
  eqeqeq: "error",
  "no-var": "error",
  "prefer-const": "error",
};

export default [
  {
    files: ["**/*.js", "**/*.mjs"],
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: GLOBALES_NAVEGADOR,
    },
    rules: { ...REGLAS_RECOMENDADAS, ...REGLAS_DEL_NUCLEO },
  },
];
