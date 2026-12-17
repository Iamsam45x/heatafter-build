import * as Cesium from "cesium";

export function createFacadeShader(strength = 0.8, upAxis = 1, debug = false) {
  return new Cesium.CustomShader({
    mode: Cesium.CustomShaderMode.MODIFY_MATERIAL,
    lightingModel: Cesium.LightingModel.PBR,
    uniforms: {
      u_strength: { type: Cesium.UniformType.FLOAT, value: strength },
      u_upAxis: { type: Cesium.UniformType.FLOAT, value: upAxis },
      u_debug: { type: Cesium.UniformType.FLOAT, value: debug ? 1 : 0 },
    },
    fragmentShaderText: `
      void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material) {
        vec3 p = fsInput.attributes.positionMC;
        vec3 n = cross(dFdx(p), dFdy(p));
        float nl = length(n);
        if (nl < 1e-8) return;
        n = normalize(n);
        bool zUp = u_upAxis > 1.5;
        vec3 upVec = zUp ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
        float wall = 1.0 - smoothstep(0.25, 0.55, abs(dot(n, upVec)));
        if (u_debug > 0.5) {
          material.diffuse = mix(vec3(0.1, 0.8, 0.2), vec3(0.9, 0.1, 0.1), wall);
          return;
        }
        float h = dot(p, upVec);
        float fade = 1.0 - smoothstep(350.0, 800.0, length(fsInput.attributes.positionEC));
        float amount = wall * fade * u_strength;
        if (amount < 0.01) return;
        vec3 tangent = cross(upVec, n);
        float tangentLength = length(tangent);
        tangent = tangentLength > 0.001 ? tangent / tangentLength : vec3(1.0, 0.0, 0.0);
        vec2 cell = vec2(dot(p, tangent) / 3.0, h / 3.2);
        vec2 f = fract(cell);
        float windowGrid = step(0.2, f.x) * step(f.x, 0.8) * step(0.3, f.y) * step(f.y, 0.8);
        float slab = 1.0 - step(0.06, f.y);
        material.diffuse = mix(material.diffuse, vec3(0.10, 0.17, 0.26), windowGrid * amount * 0.72);
        material.diffuse *= 1.0 - slab * amount * 0.25;
      }
    `,
  });
}
