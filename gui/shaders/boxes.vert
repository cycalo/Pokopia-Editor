// Tinted boxes for placed objects (roofs, building parts, fences, paths): one instance per box, 36 vertices.
layout(location = 0) in vec3 a_pos;      // lower corner, zone-local
layout(location = 1) in vec3 a_size;
layout(location = 2) in vec4 a_colour;   // sRGB
layout(location = 3) in uint a_flags;

layout(location = 0) out vec3 v_pos;
layout(location = 1) out vec3 v_normal;
layout(location = 2) out vec3 v_colour;
layout(location = 3) out vec3 v_local;   // position inside the box, for darker edges
layout(location = 4) flat out vec3 v_size;

const vec3 CUBE[8] = vec3[](vec3(0.0, 0.0, 0.0), vec3(1.0, 0.0, 0.0), vec3(1.0, 1.0, 0.0), vec3(0.0, 1.0, 0.0),
                            vec3(0.0, 0.0, 1.0), vec3(1.0, 0.0, 1.0), vec3(1.0, 1.0, 1.0), vec3(0.0, 1.0, 1.0));
const int CUBE_IDX[36] = int[](0, 3, 2, 0, 2, 1,  4, 5, 6, 4, 6, 7,  0, 4, 7, 0, 7, 3,
                               1, 2, 6, 1, 6, 5,  0, 1, 5, 0, 5, 4,  3, 7, 6, 3, 6, 2);
const vec3 CUBE_N[6] = vec3[](vec3(0.0, 0.0, -1.0), vec3(0.0, 0.0, 1.0), vec3(-1.0, 0.0, 0.0),
                              vec3(1.0, 0.0, 0.0), vec3(0.0, -1.0, 0.0), vec3(0.0, 1.0, 0.0));

void main() {
    vec3 c = CUBE[CUBE_IDX[gl_VertexIndex]];
    v_local = c * a_size;
    v_size = a_size;
    v_pos = a_pos + v_local;
    v_normal = CUBE_N[gl_VertexIndex / 6];
    v_colour = pow(a_colour.rgb, vec3(2.2));
    gl_Position = f.viewProj * vec4(v_pos, 1.0);
}
