const repository = "https://github.com/psyb0t/blood-wicks";
const site = "https://psyb0t.github.io";
const baseUrl = "/blood-wicks/";
const docsDir = "../docs";

export default {
  title: "blood-wicks",
  tagline: "Technical indicators from OHLCV bars, written in Blood",
  url: site,
  baseUrl,
  trailingSlash: true,
  headTags: [{
    tagName: "link",
    attributes: { rel: "describedby", href: baseUrl + "llms.txt" },
  }],
  scripts: [{ src: "https://psyb0t.github.io/analytics.js", async: true }],
  future: { faster: { rspackBundler: true, swcJsLoader: true, swcHtmlMinimizer: true } },
  organizationName: "psyb0t",
  projectName: "blood-wicks",
  onBrokenLinks: "throw",
  onBrokenAnchors: "throw",
  markdown: { format: "detect", hooks: { onBrokenMarkdownLinks: "throw" } },
  presets: [["classic", {
    blog: false,
    sitemap: { ignorePatterns: [baseUrl + "search/"] },
    theme: { customCss: "./src/css/theme.css" },
    docs: {
      path: docsDir,
      routeBasePath: "/",
      sidebarPath: "./sidebars.mjs",
      editUrl: repository + "/edit/main/docs/",
    },
  }]],
  themeConfig: {
    navbar: {
      title: "blood-wicks",
      items: [
        { type: "doc", docId: "deployment", label: "Get started", position: "left" },
        { type: "doc", docId: "api", label: "API", position: "left" },
        { type: "doc", docId: "indicators", label: "Indicators", position: "left" },
        { to: "/search/", label: "Search", position: "right" },
        { href: repository, label: "GitHub", position: "right" },
      ],
    },
    footer: {
      links: [{
        title: "Project",
        items: [
          { label: "Releases", href: repository + "/releases" },
          { label: "Agent index", href: site + baseUrl + "llms.txt" },
          { label: "Full agent docs", href: site + baseUrl + "llms-full.txt" },
          { label: "Buy me a coffee", href: "https://buymeacoffee.com/psyb0t" },
        ],
      }],
    },
    colorMode: { defaultMode: "dark", respectPrefersColorScheme: true },
  },
};
