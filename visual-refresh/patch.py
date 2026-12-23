from pathlib import Path
import sys

particle_path = Path(sys.argv[1])
style_path = Path(sys.argv[2])
particle = particle_path.read_text()
style = style_path.read_text()

def replace_once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    return source.replace(old, new, 1)

# A separate lightweight WebGL program draws a fine local mesh behind the points.
link_shaders = r"""
const LINK_VERTEX_SHADER = `
attribute vec2 aPosition;
attribute vec4 aColor;
attribute float aPhase;
uniform float uTime;
varying vec4 vLinkColor;
void main() {
  float pulse = 0.78 + 0.22 * sin(uTime * 0.92 + aPhase);
  vLinkColor = vec4(aColor.rgb, aColor.a * pulse);
  gl_Position = vec4(aPosition, 0.0, 1.0);
}
`;

const LINK_FRAGMENT_SHADER = `
precision mediump float;
varying vec4 vLinkColor;
void main() {
  gl_FragColor = vLinkColor;
}
`;
"""
particle = replace_once(particle, "function compileShader(gl, type, source) {", link_shaders + "\nfunction compileShader(gl, type, source) {", "link shader insertion")

make_link_program = """
function makeLinkProgram(gl) {
  const vertex = compileShader(gl, gl.VERTEX_SHADER, LINK_VERTEX_SHADER);
  const fragment = compileShader(gl, gl.FRAGMENT_SHADER, LINK_FRAGMENT_SHADER);
  const program = gl.createProgram();
  gl.attachShader(program, vertex);
  gl.attachShader(program, fragment);
  gl.linkProgram(program);
  gl.deleteShader(vertex);
  gl.deleteShader(fragment);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    const message = gl.getProgramInfoLog(program) || 'Particle-link shader link failed';
    gl.deleteProgram(program);
    throw new Error(message);
  }
  return program;
}

"""
particle = replace_once(particle, "function luminance(r, g, b) {", make_link_program + "function luminance(r, g, b) {", "link program helper")

link_builder = """
function buildLinkIndices(uvs, colors, count, width, height) {
  if (count < 2) return new Uint32Array(0);
  const spacing = Math.sqrt((width * height) / count);
  const cellSize = Math.max(8, Math.min(28, spacing * 2.25));
  const maxDistance = spacing * 2.45;
  const maxDistanceSq = maxDistance * maxDistance;
  const columns = Math.max(1, Math.ceil(width / cellSize));
  const rows = Math.max(1, Math.ceil(height / cellSize));
  const bins = new Map();
  const cellFor = (x, y) => {
    const gx = Math.min(columns - 1, Math.floor(x / cellSize));
    const gy = Math.min(rows - 1, Math.floor(y / cellSize));
    return { gx, gy, key: gy * columns + gx };
  };

  for (let i = 0; i < count; i++) {
    if (colors[i * 4 + 3] < 0.16) continue;
    const cell = cellFor(uvs[i * 2] * width, uvs[i * 2 + 1] * height);
    let bucket = bins.get(cell.key);
    if (!bucket) bins.set(cell.key, bucket = []);
    bucket.push(i);
  }

  const pairs = [];
  const maxLinks = Math.floor(count * 1.08);
  for (let i = 0; i < count && pairs.length / 2 < maxLinks; i++) {
    if (colors[i * 4 + 3] < 0.16) continue;
    const x = uvs[i * 2] * width;
    const y = uvs[i * 2 + 1] * height;
    const cell = cellFor(x, y);
    const best = [];

    for (let oy = -1; oy <= 1; oy++) {
      for (let ox = -1; ox <= 1; ox++) {
        const gx = cell.gx + ox;
        const gy = cell.gy + oy;
        if (gx < 0 || gy < 0 || gx >= columns || gy >= rows) continue;
        const bucket = bins.get(gy * columns + gx);
        if (!bucket) continue;
        for (const j of bucket) {
          if (j <= i) continue;
          const dx = x - uvs[j * 2] * width;
          const dy = y - uvs[j * 2 + 1] * height;
          const distanceSq = dx * dx + dy * dy;
          if (distanceSq > maxDistanceSq) continue;

          const colorDelta =
            Math.abs(colors[i * 4] - colors[j * 4]) +
            Math.abs(colors[i * 4 + 1] - colors[j * 4 + 1]) +
            Math.abs(colors[i * 4 + 2] - colors[j * 4 + 2]);
          if (colorDelta > 1.05) continue;
          best.push({ index: j, distanceSq });
        }
      }
    }

    best.sort((a, b) => a.distanceSq - b.distanceSq);
    for (let k = 0; k < Math.min(2, best.length) && pairs.length / 2 < maxLinks; k++) {
      pairs.push(i, best[k].index);
    }
  }
  return new Uint32Array(pairs);
}

"""
particle = replace_once(particle, "export class ParticleField {", link_builder + "export class ParticleField {", "local particle-link builder")

particle = replace_once(
    particle,
    "    this.program = null;\n    this.attribs = {};",
    "    this.program = null;\n    this.linkProgram = null;\n    this.linkAttribs = {};\n    this.linkUniforms = {};\n    this.linkBuffers = {};\n    this.linkVertexCount = 0;\n    this.attribs = {};",
    "constructor link state"
)

uniform_block = """      for (const name of ['uTime', 'uProgress', 'uMode', 'uDpr', 'uTouchStrength', 'uPointer', 'uResolution']) {
        this.uniforms[name] = gl.getUniformLocation(this.program, name);
      }
      gl.enable(gl.BLEND);"""
uniform_replacement = """      for (const name of ['uTime', 'uProgress', 'uMode', 'uDpr', 'uTouchStrength', 'uPointer', 'uResolution']) {
        this.uniforms[name] = gl.getUniformLocation(this.program, name);
      }
      this.linkProgram = makeLinkProgram(gl);
      this.linkAttribs.aPosition = gl.getAttribLocation(this.linkProgram, 'aPosition');
      this.linkAttribs.aColor = gl.getAttribLocation(this.linkProgram, 'aColor');
      this.linkAttribs.aPhase = gl.getAttribLocation(this.linkProgram, 'aPhase');
      this.linkUniforms.uTime = gl.getUniformLocation(this.linkProgram, 'uTime');
      this.linkBuffers.positions = gl.createBuffer();
      this.linkBuffers.colors = gl.createBuffer();
      this.linkBuffers.phases = gl.createBuffer();
      gl.useProgram(this.program);
      gl.enable(gl.BLEND);"""
particle = replace_once(particle, uniform_block, uniform_replacement, "link program initialisation")

particle = replace_once(
    particle,
    "      const palette = Math.random();\n      let color;\n      if (palette < 0.43) color = [0.50, 0.85, 0.69];\n      else if (palette < 0.70) color = [0.88, 0.66, 0.48];\n      else if (palette < 0.88) color = [0.55, 0.72, 0.82];\n      else color = [0.79, 0.80, 0.69];",
    "      const palette = Math.random();\n      let color;\n      if (palette < 0.36) color = [1.00, 0.36, 0.58];\n      else if (palette < 0.61) color = [1.00, 0.60, 0.48];\n      else if (palette < 0.83) color = [0.55, 0.88, 0.58];\n      else color = [1.00, 0.86, 0.70];",
    "ambient lily palette"
)

particle = replace_once(
    particle,
    "    this.base = { uvs, colors, sizes, count, ambient: true };",
    "    const linkIndices = buildLinkIndices(uvs, colors, count, 1100, 1100);\n    this.base = { uvs, colors, sizes, count, ambient: true, aspect: 1, linkIndices };",
    "ambient link indices"
)

old_color = """      const sat = 1.13;
      const lift = 0.028;
      const rr = Math.min(1, Math.max(0, (p.lum + (p.r - p.lum) * sat) * 1.07 + lift));
      const gg = Math.min(1, Math.max(0, (p.lum + (p.g - p.lum) * sat) * 1.07 + lift));
      const bb = Math.min(1, Math.max(0, (p.lum + (p.b - p.lum) * sat) * 1.07 + lift));
      const alpha = (0.38 + p.lum * 0.48) * p.alpha;
      colors.set([rr, gg, bb, alpha], i * 4);
      sizes[i] = Math.max(0.56, 0.78 + Math.random() * 1.35 + (1 - p.edge) * 0.38 - p.edge * 0.22);"""
new_color = """      const sat = 1.20;
      const lift = 0.052;
      const rr = Math.min(1, Math.max(0, (p.lum + (p.r - p.lum) * sat) * 1.10 + lift));
      const gg = Math.min(1, Math.max(0, (p.lum + (p.g - p.lum) * sat) * 1.10 + lift));
      const bb = Math.min(1, Math.max(0, (p.lum + (p.b - p.lum) * sat) * 1.10 + lift));
      // A restrained rose highlight lifts fine contours without recolouring the photograph.
      const rose = Math.min(0.24, p.edge * 0.18 + Math.max(0, p.lum - 0.55) * 0.16);
      const red = rr * (1 - rose) + rose;
      const green = gg * (1 - rose) + rose * 0.43;
      const blue = bb * (1 - rose) + rose * 0.56;
      const alpha = (0.52 + p.lum * 0.46) * p.alpha;
      colors.set([red, green, blue, alpha], i * 4);
      sizes[i] = Math.max(0.72, 1.00 + Math.random() * 1.58 + (1 - p.edge) * 0.40 - p.edge * 0.12);"""
particle = replace_once(particle, old_color, new_color, "brighter photo colour treatment")

particle = replace_once(
    particle,
    "    this.base = { uvs, colors, sizes, count, ambient: false, aspect: sampleW / sampleH };",
    "    const linkIndices = buildLinkIndices(uvs, colors, count, sampleW, sampleH);\n    this.base = { uvs, colors, sizes, count, ambient: false, aspect: sampleW / sampleH, linkIndices };",
    "photo link indices"
)

particle = replace_once(
    particle,
    "    gl.uniform2f(this.uniforms.uResolution, this.cssWidth || 1, this.cssHeight || 1);\n  }\n\n  bindArray(name, data, size) {",
    "    this.gl.uniform2f(this.uniforms.uResolution, this.cssWidth || 1, this.cssHeight || 1);\n    this.uploadLinks(base, drawW, drawH, ambient);\n  }\n\n  bindArray(name, data, size) {",
    "upload local links"
)

link_methods = """
  uploadLinks(base, drawW, drawH, ambient) {
    const indices = base.linkIndices || [];
    this.linkVertexCount = indices.length;
    if (!this.gl || !indices.length) return;

    const positions = new Float32Array(indices.length * 2);
    const colors = new Float32Array(indices.length * 4);
    const phases = new Float32Array(indices.length);
    for (let v = 0; v < indices.length; v++) {
      const i = indices[v];
      const ux = base.uvs[i * 2];
      const uy = base.uvs[i * 2 + 1];
      if (ambient) {
        positions[v * 2] = ux * 1.96 - 0.98;
        positions[v * 2 + 1] = 0.98 - uy * 1.96;
      } else {
        const px = (ux - 0.5) * drawW;
        const py = (0.5 - uy) * drawH;
        positions[v * 2] = px / (this.cssWidth * 0.5);
        positions[v * 2 + 1] = py / (this.cssHeight * 0.5);
      }

      const r = base.colors[i * 4];
      const g = base.colors[i * 4 + 1];
      const b = base.colors[i * 4 + 2];
      const lum = luminance(r, g, b);
      // The mesh borrows the photograph's colour, warmed with Lily's rose light.
      colors[v * 4] = Math.min(1, r * 0.82 + 0.18);
      colors[v * 4 + 1] = Math.min(1, g * 0.82 + 0.18 * 0.43);
      colors[v * 4 + 2] = Math.min(1, b * 0.82 + 0.18 * 0.56);
      colors[v * 4 + 3] = ambient ? 0.012 + lum * 0.018 : 0.042 + lum * 0.052;
      phases[v] = ((i * 0.61803398875) % 1) * 6.2831853;
    }

    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.positions);
    gl.bufferData(gl.ARRAY_BUFFER, positions, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.colors);
    gl.bufferData(gl.ARRAY_BUFFER, colors, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.phases);
    gl.bufferData(gl.ARRAY_BUFFER, phases, gl.STATIC_DRAW);
  }

  bindLinkAttributes() {
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.positions);
    gl.enableVertexAttribArray(this.linkAttribs.aPosition);
    gl.vertexAttribPointer(this.linkAttribs.aPosition, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.colors);
    gl.enableVertexAttribArray(this.linkAttribs.aColor);
    gl.vertexAttribPointer(this.linkAttribs.aColor, 4, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.phases);
    gl.enableVertexAttribArray(this.linkAttribs.aPhase);
    gl.vertexAttribPointer(this.linkAttribs.aPhase, 1, gl.FLOAT, false, 0, 0);
  }

  bindPointAttributes() {
    const gl = this.gl;
    const sizes = { aTarget: 2, aStart: 2, aColor: 4, aSize: 1, aRandom: 4 };
    for (const [name, size] of Object.entries(sizes)) {
      const location = this.attribs[name];
      gl.bindBuffer(gl.ARRAY_BUFFER, this.buffers[name]);
      gl.enableVertexAttribArray(location);
      gl.vertexAttribPointer(location, size, gl.FLOAT, false, 0, 0);
    }
  }

"""
particle = replace_once(particle, "  replay() {", link_methods + "  replay() {", "link upload and binding methods")

particle = replace_once(
    particle,
    "    gl.clear(gl.COLOR_BUFFER_BIT);\n    gl.uniform1f(this.uniforms.uTime, this.elapsed);",
    "    gl.clear(gl.COLOR_BUFFER_BIT);\n    if (this.linkProgram && this.linkVertexCount > 0) {\n      gl.useProgram(this.linkProgram);\n      gl.uniform1f(this.linkUniforms.uTime, this.elapsed);\n      this.bindLinkAttributes();\n      gl.drawArrays(gl.LINES, 0, this.linkVertexCount);\n    }\n    gl.useProgram(this.program);\n    this.bindPointAttributes();\n    gl.uniform1f(this.uniforms.uTime, this.elapsed);",
    "draw connected mesh behind particles"
)

particle = replace_once(
    particle,
    "      if (this.program) this.gl.deleteProgram(this.program);\n    }",
    "      if (this.program) this.gl.deleteProgram(this.program);\n      Object.values(this.linkBuffers).forEach(buffer => this.gl.deleteBuffer(buffer));\n      if (this.linkProgram) this.gl.deleteProgram(this.linkProgram);\n    }",
    "dispose link resources"
)

# Give particles more luminous volume while keeping natural image colours legible.
particle = replace_once(
    particle,
    "    this.base = { ...old, uvs, colors, sizes, count: nextCount };",
    "    const linkWidth = 1200;\n    const linkHeight = linkWidth / (old.aspect || 1);\n    const linkIndices = buildLinkIndices(uvs, colors, nextCount, linkWidth, linkHeight);\n    this.base = { ...old, uvs, colors, sizes, count: nextCount, linkIndices };",
    "rebuild links after adaptive particle reduction"
)

particle = replace_once(
    particle,
    "  float sparkle = pow(max(0.0, sin(uTime * 1.15 + aRandom.x * 37.0 + aRandom.y * 19.0)), 18.0);",
    "  float sparkle = pow(max(0.0, sin(uTime * 1.15 + aRandom.x * 37.0 + aRandom.y * 19.0)), 15.0);",
    "sparkle definition"
)
particle = replace_once(
    particle,
    "  float ambientAlpha = 0.30 + 0.28 * sin(uTime * 0.55 + aRandom.w * 6.2831);",
    "  float ambientAlpha = 0.38 + 0.30 * sin(uTime * 0.55 + aRandom.w * 6.2831);",
    "ambient brightness"
)
particle = replace_once(
    particle,
    "  vAlpha = aColor.a * (uMode > 0.5 ? ambientAlpha : formationAlpha * shimmer);\n  vSparkle = sparkle * (uMode > 0.5 ? 0.04 : (0.08 + 0.12 * aRandom.z));\n  gl_Position = vec4(pos, 0.0, 1.0);\n  gl_PointSize = aSize * uDpr * (1.0 + sparkle * 0.5);",
    "  float depthLayer = aRandom.w;\n  vec2 depthDrift = vec2(\n    sin(uTime * 0.19 + aRandom.y * 6.2831),\n    cos(uTime * 0.16 + aRandom.x * 6.2831)\n  );\n  pos += depthDrift * (depthLayer - 0.5) * 0.005;\n  vAlpha = aColor.a * (uMode > 0.5 ? ambientAlpha : formationAlpha * shimmer) * (0.90 + depthLayer * 0.38);\n  vSparkle = sparkle * (uMode > 0.5 ? 0.055 : (0.12 + 0.18 * aRandom.z));\n  gl_Position = vec4(pos, 0.0, 1.0);\n  gl_PointSize = aSize * uDpr * (1.12 + depthLayer * 0.62 + sparkle * 0.72);",
    "depth and brightness vertex treatment"
)
particle = replace_once(
    particle,
    "  float alpha = (halo * 0.32 + core * 0.78) * vAlpha + vSparkle * exp(-r * r * 18.0);",
    "  float alpha = (halo * 0.42 + core * 0.92) * vAlpha + vSparkle * exp(-r * r * 13.0);",
    "brighter particle glow"
)
particle = replace_once(
    particle,
    "      gl.clearColor(0.006, 0.010, 0.013, 1.0);",
    "      gl.clearColor(0.003, 0.002, 0.004, 1.0);",
    "deeper black backdrop"
)
particle = replace_once(
    particle,
    "    ctx.fillStyle = '#030507';",
    "    ctx.fillStyle = '#030305';",
    "fallback background"
)

# Preserve the existing app layout, but move its accent system from mint to Lily's rose/leaf palette.
style = replace_once(style, "  background: #030507;\n  color: #edf0ed;", "  background: #030305;\n  color: #f5eef1;", "root base palette")
style = replace_once(style, "  --muted: rgba(222, 231, 228, .54);\n  --line: rgba(219, 236, 229, .16);\n  --accent: #c4f3dc;", "  --muted: rgba(241, 225, 231, .56);\n  --line: rgba(255, 170, 196, .17);\n  --accent: #ff9fbd;", "root accent tokens")
style = replace_once(style, "body { background: #030507;", "body { background: #030305;", "body background")
style = replace_once(style, ".app-shell { position: relative; isolation: isolate; min-height: 100dvh; background: radial-gradient(ellipse at 49% 54%, #0b1516 0%, #05090b 41%, #030507 78%); overflow: hidden; }", ".app-shell { position: relative; isolation: isolate; min-height: 100dvh; background: radial-gradient(ellipse at 52% 48%, rgba(72, 20, 40, .24) 0%, rgba(25, 30, 19, .13) 34%, #030305 78%); overflow: hidden; }", "shell atmosphere")
style = style.replace("color: rgba(227, 239, 233, .72)", "color: rgba(249, 225, 234, .76)")
style = style.replace("background: #b5efda; box-shadow: 0 0 9px rgba(169, 250, 211, .7)", "background: #ff9fbd; box-shadow: 0 0 10px rgba(255, 111, 159, .82)")
style = style.replace("color: rgba(199, 231, 216, .57)", "color: rgba(255, 176, 199, .66)")
style = style.replace("color: #b8e4ce", "color: #ffb3c9")
style = style.replace("color: rgba(212, 224, 217, .6)", "color: rgba(235, 220, 226, .64)")
style = style.replace("border: 1px solid rgba(190, 242, 215, .36); border-radius: 30px; color: #e8f6ed; background: linear-gradient(135deg, rgba(91, 150, 122, .25), rgba(29, 56, 48, .30)); box-shadow: 0 0 35px rgba(103, 220, 163, .08)", "border: 1px solid rgba(255, 164, 191, .42); border-radius: 30px; color: #fff0f4; background: linear-gradient(135deg, rgba(150, 54, 89, .28), rgba(49, 26, 34, .34)); box-shadow: 0 0 35px rgba(255, 91, 145, .12)")
style = style.replace("background: rgba(113, 183, 145, .24); border-color: rgba(202, 252, 222, .66); box-shadow: 0 0 42px rgba(103, 220, 163, .16)", "background: rgba(206, 79, 123, .25); border-color: rgba(255, 197, 215, .72); box-shadow: 0 0 42px rgba(255, 91, 145, .22)")
style = style.replace("color: #c7f5d9; font-size: 15px; text-shadow: 0 0 12px #a3ffd0", "color: #ffc2d3; font-size: 15px; text-shadow: 0 0 14px #ff6f9f")
style = style.replace("color: rgba(216, 242, 225, .75)", "color: rgba(255, 213, 225, .82)")
style = style.replace("color: rgba(192, 207, 198, .35)", "color: rgba(216, 198, 205, .40)")
style = style.replace("background: #8dd9b1; box-shadow: 0 0 8px #8dd9b1", "background: #94e08b; box-shadow: 0 0 8px #94e08b")
style = style.replace("color: rgba(205, 229, 215, .42)", "color: rgba(255, 190, 208, .48)")
style = style.replace("background: #a5efc5; border-radius: 50%; box-shadow: 0 0 10px #85e8b3", "background: #a0e88f; border-radius: 50%; box-shadow: 0 0 10px #8be77c")
style = style.replace("border: 1px solid rgba(209, 235, 220, .13)", "border: 1px solid rgba(255, 175, 199, .17)")
style = style.replace("color: rgba(232, 242, 235, .75)", "color: rgba(247, 231, 236, .78)")
style = style.replace("color: #effff4; background: rgba(169, 229, 195, .11)", "color: #fff2f6; background: rgba(255, 142, 178, .13)")
style = style.replace("color: #bcebd0", "color: #ffacc5")
style = style.replace("border: 1px solid rgba(214, 239, 223, .15)", "border: 1px solid rgba(255, 171, 196, .18)")
style = style.replace("color: rgba(234, 246, 237, .85)", "color: rgba(255, 238, 243, .9)")
style = style.replace("color: rgba(224, 242, 230, .75)", "color: rgba(255, 229, 237, .8)")
style = style.replace("border: 1px solid rgba(190, 239, 211, .25); border-top-color: #b8f1d0;", "border: 1px solid rgba(255, 173, 198, .28); border-top-color: #ffabc4;")
style = style.replace("box-shadow: 0 0 14px rgba(157, 239, 191, .2)", "box-shadow: 0 0 14px rgba(255, 124, 166, .22)")



# Cinematic presentation inspired by the ASCII portrait project.
# Retain the photo-to-particle artwork; add camera, atmosphere and interaction layers.

old_link_vertex = """const LINK_VERTEX_SHADER = \`
attribute vec2 aPosition;
attribute vec4 aColor;
attribute float aPhase;
uniform float uTime;
varying vec4 vLinkColor;
void main() {
  float pulse = 0.78 + 0.22 * sin(uTime * 0.92 + aPhase);
  vLinkColor = vec4(aColor.rgb, aColor.a * pulse);
  gl_Position = vec4(aPosition, 0.0, 1.0);
}
\`;"""

new_link_vertex = """const LINK_VERTEX_SHADER = \`
attribute vec2 aPosition;
attribute vec4 aColor;
attribute float aPhase;
attribute vec4 aRandom;
uniform float uTime;
uniform float uMode;
uniform float uProgress;
uniform float uTouchStrength;
uniform float uCameraZoom;
uniform vec2 uPointer;
uniform vec2 uResolution;
varying vec4 vLinkColor;
void main() {
  vec2 pos = aPosition;
  if (uMode > 0.5) {
    pos += vec2(
      sin(uTime * (0.16 + aRandom.x * 0.12) + aRandom.y * 6.2831),
      cos(uTime * (0.13 + aRandom.z * 0.13) + aRandom.w * 6.2831)
    ) * (0.008 + aRandom.x * 0.012);
  } else {
    float breath = sin(uTime * 0.82 + aRandom.y * 6.2831) * 0.0017;
    pos += vec2(breath, cos(uTime * 0.72 + aRandom.z * 6.2831) * 0.0017);
  }
  float depthLayer = aRandom.w;
  vec2 depthDrift = vec2(
    sin(uTime * 0.19 + aRandom.y * 6.2831),
    cos(uTime * 0.16 + aRandom.x * 6.2831)
  );
  pos += depthDrift * (depthLayer - 0.5) * 0.005;
  vec2 pixelDelta = (pos - uPointer) * uResolution * 0.5;
  float distanceToTouch = length(pixelDelta);
  vec2 pushDirection = normalize(pos - uPointer + vec2(0.00001, 0.00001));
  float push = exp(-distanceToTouch / 84.0) * uTouchStrength;
  pos += pushDirection * push * 0.24;
  float ripple = sin(distanceToTouch * 0.038 - uTime * 5.0)
    * exp(-distanceToTouch / 230.0) * uTouchStrength;
  pos += pushDirection * ripple * 0.010;
  pos *= uCameraZoom;
  float pulse = 0.78 + 0.22 * sin(uTime * 0.92 + aPhase);
  float formed = uMode > 0.5 ? 1.0 : smoothstep(0.02, 0.52, uProgress);
  vLinkColor = vec4(aColor.rgb, aColor.a * pulse * formed);
  gl_Position = vec4(pos, 0.0, 1.0);
}
\`;"""

particle = replace_once(particle, old_link_vertex, new_link_vertex, "cinematic moving particle links")

particle = replace_once(
    particle,
    "uniform vec2 uResolution;\n\nvarying vec4 vColor;",
    "uniform vec2 uResolution;\nuniform float uCameraZoom;\n\nvarying vec4 vColor;",
    "camera zoom uniform"
)

particle = replace_once(
    particle,
    "  pos += pushDirection * push * 0.24;\n\n  float shimmer",
    "  pos += pushDirection * push * 0.24;\n  float touchRipple = sin(distanceToTouch * 0.038 - uTime * 5.0)\n    * exp(-distanceToTouch / 230.0) * uTouchStrength;\n  pos += pushDirection * touchRipple * 0.010;\n\n  float shimmer",
    "touch ripple movement"
)

particle = replace_once(
    particle,
    "  gl_Position = vec4(pos, 0.0, 1.0);\n  gl_PointSize",
    "  pos *= uCameraZoom;\n  gl_Position = vec4(pos, 0.0, 1.0);\n  gl_PointSize",
    "cinematic particle camera"
)

particle = replace_once(
    particle,
    "    this.linkBuffers.phases = gl.createBuffer();",
    "    this.linkBuffers.phases = gl.createBuffer();\n      this.linkBuffers.randoms = gl.createBuffer();",
    "link random buffer"
)

particle = replace_once(
    particle,
    "      this.linkUniforms.uTime = gl.getUniformLocation(this.linkProgram, 'uTime');",
    "      for (const name of ['uTime', 'uMode', 'uProgress', 'uTouchStrength', 'uCameraZoom', 'uPointer', 'uResolution']) {\n        this.linkUniforms[name] = gl.getUniformLocation(this.linkProgram, name);\n      }",
    "link animation uniforms"
)

particle = replace_once(
    particle,
    "for (const name of ['uTime', 'uProgress', 'uMode', 'uDpr', 'uTouchStrength', 'uPointer', 'uResolution'])",
    "for (const name of ['uTime', 'uProgress', 'uMode', 'uDpr', 'uTouchStrength', 'uPointer', 'uResolution', 'uCameraZoom'])",
    "point camera uniform location"
)

particle = replace_once(
    particle,
    "      this.linkAttribs.aPhase = gl.getAttribLocation(this.linkProgram, 'aPhase');",
    "      this.linkAttribs.aPhase = gl.getAttribLocation(this.linkProgram, 'aPhase');\n      this.linkAttribs.aRandom = gl.getAttribLocation(this.linkProgram, 'aRandom');",
    "link random attribute location"
)

particle = replace_once(
    particle,
    "    this.assemblyDuration = 5.25;\n    this.elapsed = 0;",
    "    this.assemblyDuration = 5.25;\n    this.cameraElapsed = 2.35;\n    this.cameraZoom = 1.0;\n    this.elapsed = 0;",
    "initial camera state"
)

particle = replace_once(
    particle,
    "    this.progress = 0;\n    this.assemblyElapsed = 0;\n    this.qualityChecked = false;",
    "    this.progress = 0;\n    this.assemblyElapsed = 0;\n    this.cameraElapsed = 0;\n    this.cameraZoom = 1.115;\n    this.qualityChecked = false;",
    "new photo camera state"
)

particle = replace_once(
    particle,
    "    this.progress = 0;\n    this.assemblyElapsed = 0;\n    this.uploadBase(this.base, false);",
    "    this.progress = 0;\n    this.assemblyElapsed = 0;\n    this.cameraElapsed = 0;\n    this.cameraZoom = 1.115;\n    this.uploadBase(this.base, false);",
    "replay camera state"
)

particle = replace_once(
    particle,
    "    this.bindArray('aTarget', targets, 2);",
    "    base.randoms = randoms;\n    this.bindArray('aTarget', targets, 2);",
    "retain random attributes for links"
)

particle = replace_once(
    particle,
    "    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.phases);\n    gl.bufferData(gl.ARRAY_BUFFER, phases, gl.STATIC_DRAW);",
    "    const randoms = new Float32Array(indices.length * 4);\n    for (let v = 0; v < indices.length; v++) {\n      const i = indices[v];\n      randoms.set(base.randoms.subarray(i * 4, i * 4 + 4), v * 4);\n    }\n    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.phases);\n    gl.bufferData(gl.ARRAY_BUFFER, phases, gl.STATIC_DRAW);\n    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.randoms);\n    gl.bufferData(gl.ARRAY_BUFFER, randoms, gl.STATIC_DRAW);",
    "link random attribute data"
)

particle = replace_once(
    particle,
    "    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.phases);\n    gl.enableVertexAttribArray(this.linkAttribs.aPhase);\n    gl.vertexAttribPointer(this.linkAttribs.aPhase, 1, gl.FLOAT, false, 0, 0);",
    "    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.phases);\n    gl.enableVertexAttribArray(this.linkAttribs.aPhase);\n    gl.vertexAttribPointer(this.linkAttribs.aPhase, 1, gl.FLOAT, false, 0, 0);\n    gl.bindBuffer(gl.ARRAY_BUFFER, this.linkBuffers.randoms);\n    gl.enableVertexAttribArray(this.linkAttribs.aRandom);\n    gl.vertexAttribPointer(this.linkAttribs.aRandom, 4, gl.FLOAT, false, 0, 0);",
    "link random attribute binding"
)

particle = replace_once(
    particle,
    "    if (this.mode === 'photo' && this.progress < 1) {\n      this.assemblyElapsed += dt;\n      this.progress = Math.min(1, this.assemblyElapsed / this.assemblyDuration);\n    }",
    "    if (this.mode === 'photo') {\n      if (this.progress < 1) {\n        this.assemblyElapsed += dt;\n        this.progress = Math.min(1, this.assemblyElapsed / this.assemblyDuration);\n      }\n      this.cameraElapsed += dt;\n      const cameraT = Math.min(1, this.cameraElapsed / 2.35);\n      const cameraEase = cameraT * cameraT * (3 - 2 * cameraT);\n      this.cameraZoom = 1.0 + 0.115 * (1 - cameraEase);\n    } else {\n      this.cameraZoom = 1.0;\n    }",
    "cinematic camera pull back"
)

particle = replace_once(
    particle,
    "      gl.uniform1f(this.linkUniforms.uTime, this.elapsed);\n      this.bindLinkAttributes();",
    "      gl.uniform1f(this.linkUniforms.uTime, this.elapsed);\n      gl.uniform1f(this.linkUniforms.uMode, this.mode === 'ambient' ? 1 : 0);\n      gl.uniform1f(this.linkUniforms.uProgress, this.mode === 'ambient' ? 1 : this.progress);\n      gl.uniform1f(this.linkUniforms.uTouchStrength, this.touchStrength);\n      gl.uniform1f(this.linkUniforms.uCameraZoom, this.cameraZoom);\n      gl.uniform2f(this.linkUniforms.uPointer, this.pointer[0], this.pointer[1]);\n      gl.uniform2f(this.linkUniforms.uResolution, this.cssWidth || 1, this.cssHeight || 1);\n      this.bindLinkAttributes();",
    "moving link uniforms"
)

particle = replace_once(
    particle,
    "    gl.uniform2f(this.uniforms.uResolution, this.cssWidth || 1, this.cssHeight || 1);\n    gl.drawArrays(gl.POINTS, 0, this.particleCount);",
    "    gl.uniform2f(this.uniforms.uResolution, this.cssWidth || 1, this.cssHeight || 1);\n    gl.uniform1f(this.uniforms.uCameraZoom, this.cameraZoom);\n    gl.drawArrays(gl.POINTS, 0, this.particleCount);",
    "point camera uniform update"
)

particle = replace_once(
    particle,
    "    this.pointer = [x * 2 - 1, 1 - y * 2];",
    "    this.pointer = [x * 2 - 1, 1 - y * 2];\n    const shell = this.canvas.closest('.app-shell');\n    if (shell) {\n      shell.style.setProperty('--light-x', String(x * 100) + '%');\n      shell.style.setProperty('--light-y', String(y * 100) + '%');\n    }",
    "cursor-following spotlight"
)

# Cinematic atmosphere: soft moving light, fine dust and a restrained beam.
old_shell = ".app-shell { position: relative; isolation: isolate; min-height: 100dvh; background: radial-gradient(ellipse at 52% 48%, rgba(72, 20, 40, .24) 0%, rgba(25, 30, 19, .13) 34%, #030305 78%); overflow: hidden; }"
new_shell = old_shell + """
.app-shell { --light-x: 50%; --light-y: 48%; }
.app-shell::before {
  content: ''; position: absolute; z-index: 1; inset: -12%; pointer-events: none;
  opacity: .42; mix-blend-mode: screen;
  background-image:
    radial-gradient(ellipse 24% 22% at var(--light-x) var(--light-y), rgba(255, 151, 186, .13), transparent 76%),
    radial-gradient(1px 1px at 12% 18%, rgba(255, 222, 232, .65) 98%, transparent),
    radial-gradient(1.2px 1.2px at 72% 28%, rgba(255, 188, 211, .55) 98%, transparent),
    radial-gradient(1px 1px at 38% 74%, rgba(221, 255, 208, .42) 98%, transparent),
    radial-gradient(1.4px 1.4px at 88% 82%, rgba(255, 223, 231, .48) 98%, transparent);
  background-size: auto, 190px 220px, 260px 280px, 230px 250px, 310px 290px;
  animation: afterlight-dust-drift 34s linear infinite;
}
.app-shell::after {
  content: ''; position: absolute; z-index: 1; pointer-events: none; inset: -35% -45%;
  opacity: .42; mix-blend-mode: screen;
  background: linear-gradient(112deg, transparent 43%, rgba(255, 176, 199, .012) 47%, rgba(255, 205, 218, .052) 50%, rgba(192, 230, 174, .018) 52%, transparent 58%);
  transform: translate3d(-2%, 0, 0) rotate(-4deg);
  animation: afterlight-beam-drift 18s ease-in-out infinite alternate;
}
@keyframes afterlight-dust-drift {
  from { transform: translate3d(0, 0, 0); }
  to { transform: translate3d(-2.2%, 1.4%, 0); }
}
@keyframes afterlight-beam-drift {
  from { transform: translate3d(-2%, 0, 0) rotate(-4deg); opacity: .26; }
  to { transform: translate3d(2.5%, 1.2%, 0) rotate(-1.5deg); opacity: .48; }
}
"""
style = replace_once(style, old_shell, new_shell, "cinematic atmosphere overlays")

particle_path.write_text(particle)
style_path.write_text(style)
print("Added cinematic pull-back, moving particle mesh, touch ripples, pointer spotlight, drifting dust and light beam.")

