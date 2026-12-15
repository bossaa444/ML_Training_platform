import { describe, expect, it } from 'vitest';
import { imageUrl } from './api/datasets';
import en from './i18n/en.json';
import { IMAGE_ACCEPT, describeWarning, isImageName } from './images';

const keys = new Set(Object.keys(en));

describe('describeWarning', () => {
  it('splits the count from an image warning', () => {
    expect(describeWarning('image.skipped.corrupt:3')).toEqual({
      key: 'warning.image.skipped.corrupt',
      count: 3
    });
  });

  it('gives no count to a warning without one', () => {
    expect(describeWarning('dataset.encoding_replaced')).toEqual({
      key: 'warning.dataset.encoding_replaced',
      count: null
    });
  });

  it('ignores a count that is not a number', () => {
    expect(describeWarning('image.skipped.hidden:abc').count).toBeNull();
    expect(describeWarning('image.skipped.hidden:').count).toBeNull();
  });

  it.each(['corrupt', 'too_large', 'unsupported', 'hidden', 'invalid_class', 'unsafe_path'])(
    'has a translation for the reason %s',
    (reason) => {
      expect(keys.has(describeWarning(`image.skipped.${reason}:1`).key)).toBe(true);
      expect(keys.has(`images.skipped.reason.${reason}`)).toBe(true);
    }
  );
});

describe('image file names', () => {
  it('accepts the picture types the server reads', () => {
    expect(isImageName('Photo.JPG')).toBe(true);
    expect(isImageName('a.webp')).toBe(true);
    expect(isImageName('a.tiff')).toBe(false);
    expect(isImageName('jpg')).toBe(false);
  });

  it('builds the accept string for a file picker', () => {
    expect(IMAGE_ACCEPT.split(',')).toContain('.png');
  });
});

describe('imageUrl', () => {
  it('encodes the path so it stays one query value', () => {
    expect(imageUrl(3, 2, 'cat/a b&c.jpg', 'full')).toBe(
      '/api/datasets/3/versions/2/image?path=cat%2Fa%20b%26c.jpg&size=full'
    );
  });

  it('defaults to a thumbnail and keeps Thai names intact', () => {
    const url = new URL(imageUrl(1, 1, 'แมว/ภาพ.png'), 'http://x');
    expect(url.searchParams.get('path')).toBe('แมว/ภาพ.png');
    expect(url.searchParams.get('size')).toBe('thumb');
  });
});
