/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Apple-ish: keep most UI neutral, use purple only as brand/ambient
        bg: {
          0: "#070512",   // deepest base
          1: "#0E0223",   // near-black purple
          2: "#1A0638",   // dark violet
          3: "#2B0F5A",   // elevated dark purple
        },

        // Surfaces (glass + panels)
        surface: {
          1: "rgba(255,255,255,0.06)",
          2: "rgba(255,255,255,0.08)",
          3: "rgba(255,255,255,0.10)",
        },

        // Text hierarchy
        text: {
          1: "rgba(255,255,255,0.92)",
          2: "rgba(255,255,255,0.72)",
          3: "rgba(255,255,255,0.52)",
        },

        // Brand / accent
        brand: {
          400: "#8A3BBF", // soft electric purple
          500: "#6F2AA8", // primary violet
          600: "#5A1C8F", // deeper violet
        },

        // Neon accent for AI (use sparingly)
        neon: {
          400: "#4E4DFF", // blue-violet glow
        },

        // Dividers / borders
        stroke: {
          1: "rgba(255,255,255,0.10)",
          2: "rgba(255,255,255,0.06)",
        },
      },

      borderRadius: {
        xl: "16px",
        "2xl": "20px",
        "3xl": "28px",
      },

      boxShadow: {
        // Vision Pro-ish shadows
        elevate:
          "0 18px 60px rgba(0,0,0,0.45), 0 2px 0 rgba(255,255,255,0.03) inset",
        glowBrand:
          "0 0 0 1px rgba(111,42,168,0.45), 0 20px 70px rgba(111,42,168,0.16)",
        glowNeon:
          "0 0 0 1px rgba(78,77,255,0.35), 0 18px 60px rgba(78,77,255,0.14)",
        glass:
          "0 1px 0 rgba(255,255,255,0.06) inset, 0 20px 80px rgba(0,0,0,0.35)",
      },

      backdropBlur: {
        xs: "2px",
        sm: "6px",
        md: "10px",
        lg: "18px",
        xl: "28px",
      },

      backgroundImage: {
        // Ambient background gradient
        "ai-ambient":
          "radial-gradient(1200px circle at 20% 10%, rgba(111,42,168,0.25) 0%, transparent 55%), radial-gradient(900px circle at 85% 15%, rgba(78,77,255,0.22) 0%, transparent 50%), radial-gradient(900px circle at 60% 80%, rgba(138,59,191,0.18) 0%, transparent 55%), linear-gradient(135deg, #070512 0%, #0E0223 30%, #1A0638 65%, #2B0F5A 100%)",
        // Button gradient: iOS-ish glossy
        "btn-brand":
          "linear-gradient(180deg, rgba(255,255,255,0.14) 0%, rgba(255,255,255,0.06) 35%, rgba(0,0,0,0.10) 100%), linear-gradient(135deg, #8A3BBF 0%, #6F2AA8 50%, #5A1C8F 100%)",
      },

      keyframes: {
        float: {
          "0%, 100%": { transform: "translateY(0px)" },
          "50%": { transform: "translateY(-6px)" },
        },
        shimmer: {
          "0%": { backgroundPosition: "0% 0%" },
          "100%": { backgroundPosition: "200% 0%" },
        },
      },
      animation: {
        float: "float 6s ease-in-out infinite",
        shimmer: "shimmer 2.2s linear infinite",
      },

      // Motion system (Apple-ish easing)
      transitionTimingFunction: {
        'apple': 'cubic-bezier(0.22, 1, 0.36, 1)',
        'apple-bounce': 'cubic-bezier(0.34, 1.56, 0.64, 1)',
      },
      transitionDuration: {
        '250': '250ms',
        '350': '350ms',
        '400': '400ms',
        '450': '450ms',
        '600': '600ms',
      },
    },
  },
  plugins: [],
  // 禁用 oklch 颜色格式，使用传统的 RGB/HSL
  experimental: {
    optimizeUniversalDefaults: true,
  },
  // 强制使用 RGB 颜色
  future: {
    hoverOnlyWhenSupported: true,
  },
}

