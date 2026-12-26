"""Los rasgos de una foto de cara: 478 puntos, y que es pelo, piel y fondo.
   python rasgos.py foto salida.json [dibujo.png]"""
import json, sys
import numpy as np
import mediapipe as mp
from PIL import Image, ImageDraw
import os
aqui = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M = os.path.join(aqui, 'descargas', 'modelos')

def puntos(ruta):
    opciones = mp.tasks.vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=os.path.join(M, 'face_landmarker.task')),
        output_face_blendshapes=True, output_facial_transformation_matrixes=True, num_faces=1)
    with mp.tasks.vision.FaceLandmarker.create_from_options(opciones) as det:
        img = mp.Image.create_from_file(ruta)
        r = det.detect(img)
    if not r.face_landmarks:
        return None
    w, h = img.width, img.height
    p = np.array([[q.x * w, q.y * h, q.z * w] for q in r.face_landmarks[0]])
    formas = {c.category_name: round(c.score, 3) for c in r.face_blendshapes[0]} if r.face_blendshapes else {}
    matriz = np.array(r.facial_transformation_matrixes[0]).tolist() if r.facial_transformation_matrixes else None
    return p, formas, matriz, (w, h)

def clases(ruta):
    opciones = mp.tasks.vision.ImageSegmenterOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=os.path.join(M, 'selfie_multiclass.tflite')),
        output_category_mask=True, output_confidence_masks=True)
    with mp.tasks.vision.ImageSegmenter.create_from_options(opciones) as seg:
        r = seg.segment(mp.Image.create_from_file(ruta))
    return np.stack([np.squeeze(m.numpy_view()) for m in r.confidence_masks], -1)      # fondo, pelo, piel-cuerpo, piel-cara, ropa, otros

if __name__ == '__main__':
    foto, salida = sys.argv[1], sys.argv[2]
    hallado = puntos(foto)
    if hallado is None:
        print('no se ve una cara'); sys.exit(1)
    p, formas, matriz, (w, h) = hallado
    json.dump({'ancho': w, 'alto': h, 'puntos': p.round(2).tolist(), 'formas': formas, 'matriz': matriz}, open(salida, 'w'))
    print('puntos', p.shape, 'formas con peso', {k: v for k, v in formas.items() if v > 0.15})
    if matriz:
        m = np.array(matriz); 
        import math
        print('giro de la cabeza (grados): guinada %.1f cabeceo %.1f ladeo %.1f' % (
            math.degrees(math.atan2(-m[2][0], math.hypot(m[2][1], m[2][2]))), math.degrees(math.atan2(m[2][1], m[2][2])), math.degrees(math.atan2(m[1][0], m[0][0]))))
    if len(sys.argv) > 3:
        img = Image.open(foto).convert('RGB'); k = 2
        img = img.resize((w * k, h * k), Image.LANCZOS); d = ImageDraw.Draw(img)
        for i, (x, y, z) in enumerate(p):
            d.ellipse([x * k - 1.5, y * k - 1.5, x * k + 1.5, y * k + 1.5], fill=(255, 60, 60) if i < 468 else (60, 255, 60))
        c = clases(foto); np.save(salida.replace('.json', '-clases.npy'), c)
        pelo = Image.fromarray((c[..., 1] * 255).astype('uint8')).resize((w * k, h * k))
        lado = Image.new('RGB', (w * k * 2, h * k)); lado.paste(img, (0, 0)); lado.paste(Image.merge('RGB', [pelo] * 3), (w * k, 0))
        lado.save(sys.argv[3])
