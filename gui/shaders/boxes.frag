layout(location = 0) in vec3 v_pos;
layout(location = 1) in vec3 v_normal;
layout(location = 2) in vec3 v_colour;
layout(location = 3) in vec3 v_local;
layout(location = 4) flat in vec3 v_size;

#include "lighting.glsl"

layout(location = 0) out vec4 fragColor;

void main() {
    if (v_pos.y > f.groundCol.w + 0.001)
        discard;
    vec3 n = normalize(v_normal);
    // distance to the nearest edge of the face: a soft dark line along the box edges
    vec3 d = min(v_local, v_size - v_local);
    vec3 m = abs(n);
    float e = m.x > 0.5 ? min(d.y, d.z) : (m.y > 0.5 ? min(d.x, d.z) : min(d.x, d.y));
    float edge = mix(0.72, 1.0, smoothstep(0.0, 0.07, e));
    vec3 col = lit(v_colour * edge, v_pos, n, 1.0);
    fragColor = vec4(finish(withFog(col, v_pos)), 1.0);
}
