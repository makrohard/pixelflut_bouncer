from PIL import Image, ImageChops, ImageDraw, ImageOps
from itertools import compress
from operator import itemgetter

# create matrix with x/y-coords + color
# from fully black pixel of .png images, one matrix for every angle

turn_step = 3 # <- - - - - - - - - - - - - - ROTATION - degrees from one matrix to the next, 360 = no rotation
SHORT = {'000000': '0', 'FFFFFF': 'F', 'FF0000': 'F00'} # same colors, fewer bytes

def main():
    global CENTER, RADIUS, PAD, WIDTH
    # open images
    outer =  Image.open('img/O.png')
    inner =  Image.open('img/A.png')

    # scale images
    scale_factor = 0.7
    inner = scale_image(inner, scale_factor)
    outer = scale_image(outer, scale_factor)

    # middle and outer rim of the ring: it turns around the middle, the rim bounces at the edges
    left, top, right, bottom = black(outer.convert('RGBA')).getbbox()
    CENTER = (left + right) // 2, (top + bottom) // 2
    RADIUS = max(right - left, bottom - top) // 2
    PAD = max(outer.size) // 3 # free space around the image, so that nothing is cut off when it turns
    WIDTH = outer.width + 2 * PAD

    # create matrix of fully black pixels
    #color_inner = 'FFFFFF'
    color_outer = '000000'
    color_inner = 'FF0000'
    matrices = []
    inner, outer = [ImageOps.expand(black(image.convert('RGBA')), PAD) for image in (inner, outer)]
    for angle in range(0, 360, turn_step):
        matrix_inner = turn_image(inner, angle)
        matrix_outer = turn_image(outer, angle)

        # remove every nth pixel
        #matrix_outer = remove_data_points(matrix_outer, 0.3)
        matrix_inner = remove_data_points(matrix_inner, 0.3)

        # combine inner and outer image
        matrices.append(get_rows(matrix_inner, color_inner) + get_rows(matrix_outer, color_outer))
    matrix2image(matrices[0])
    return matrices

# scale the image
def scale_image(image, scale_factor):
    width, height = image.size
    new_width = int(width * scale_factor)
    new_height = int(height * scale_factor)
    return image.resize((new_width, new_height))

# turn the image around CENTER, one byte for each pixel, 0 = empty
def turn_image(image, angle):
    return image.rotate(angle, center=(CENTER[0] + PAD, CENTER[1] + PAD)).tobytes()

# fully black pixels of the image = 255
def black(img):
    r, g, b, a = img.split()
    not_black = ImageChops.lighter(ImageChops.lighter(r, g), b)
    return ImageChops.subtract(a.point(lambda v: 255 * (v > 0)), not_black.point(lambda v: 255 * (v > 0)))

# make datapackage smaller by removing pixel
def remove_data_points(matrix, percentage):
    pixels = list(compress(range(len(matrix)), matrix))
    if percentage <= 0.5:
        nth = max(1, int(1 / percentage))
        gone = pixels[nth - 1::nth]
    else:
        nth = max(1, int(1 / (1 - percentage)))
        gone = set(pixels) - set(pixels[nth - 1::nth])
    matrix = bytearray(matrix)
    for i in gone:
        matrix[i] = 0
    return matrix

# one entry for each row, pick takes the x of its pixels (and an empty end) from a list
def get_rows(matrix, color):
    column = list(range(WIDTH)) # the same number objects for all rows save memory
    rows = [(i // WIDTH - PAD, matrix[i:i + WIDTH]) for i in range(0, len(matrix), WIDTH)]
    return [(y, SHORT.get(color, color), itemgetter(*compress(column, row), -1)) for y, row in rows if any(row)]

# re-convert pixelmatrix to image and display the result
def matrix2image(rows):
    pixels = [(x - PAD, y, '#' + (color * 3 if len(color) == 1 else color))
              for y, color, pick in rows for x in pick(range(WIDTH))[:-1]]
    width = max(pixel[0] for pixel in pixels)
    height = max(pixel[1] for pixel in pixels)
    img = Image.new('RGBA', (width, height), (0, 0, 0, 255))
    draw = ImageDraw.Draw(img)
    for x, y, color in pixels:
        draw.point((x, y), fill=color)
    img.show()  #< - - - - - comment this line to prevent image popup on start - - - -

matrices = main()
