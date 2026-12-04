// Object boxes seen from the sun, for the shadow map.
layout(location = 0) in vec3 a_pos;
layout(location = 1) in vec3 a_size;
layout(location = 2) in vec4 a_colour;
layout(location = 3) in uint a_flags;

const vec3 CUBE[8] = vec3[](vec3(0.0, 0.0, 0.0), vec3(1.0, 0.0, 0.0), vec3(1.0, 1.0, 0.0), vec3(0.0, 1.0, 0.0),
                            vec3(0.0, 0.0, 1.0), vec3(1.0, 0.0, 1.0), vec3(1.0, 1.0, 1.0), vec3(0.0, 1.0, 1.0));
const int CUBE_IDX[36] = int[](0, 3, 2, 0, 2, 1,  4, 5, 6, 4, 6, 7,  0, 4, 7, 0, 7, 3,
                               1, 2, 6, 1, 6, 5,  0, 1, 5, 0, 5, 4,  3, 7, 6, 3, 6, 2);

void main() {
    vec3 p = a_pos + CUBE[CUBE_IDX[gl_VertexIndex]] * a_size;
    gl_Position = f.lightViewProj * vec4(p, 1.0);
    if (a_pos.y > f.groundCol.w - 0.5)
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}
