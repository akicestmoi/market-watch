const globals = require("globals");

// Classic multi-script page folders share top-level locals across files loaded
// in order from the HTML template (no bundler / no ES modules).
const multiScriptPageFolders = [
  "economic_charts",
  "economic_recap",
  "sector_analysis",
  "management",
  "market_recap",
  "market_charts",
];

module.exports = [
  {
    files: ["data_visualization/static/**/*.js"],
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "script",
      globals: {
        ...globals.browser,
        Chart: "readonly",
      },
    },
    rules: {
      indent: ["error", 2],
      quotes: ["error", "double"],
      semi: ["error", "always"],
      "no-unused-vars": "warn",
      "no-console": "off",
    },
  },
  {
    files: multiScriptPageFolders.map(
      (folder) => `data_visualization/static/data_visualization/js/${folder}/**/*.js`,
    ),
    rules: {
      // Functions/consts are intentionally shared with later scripts on the page.
      "no-unused-vars": "off",
    },
  },
];
