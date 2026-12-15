import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from './client';
import { predictImage, startImagePrediction } from './serving';
import { createImageRun, imageDataInfo, isImageRun, listModels } from './training';

function stubFetch(status: number, body: unknown) {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

describe('training api for images', () => {
  it('asks for the image models', async () => {
    const fetchMock = stubFetch(200, []);

    await listModels('image_classification');

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/training/models?task=image_classification',
      undefined
    );
  });

  it('starts an image run without features and with the label target', async () => {
    const fetchMock = stubFetch(202, { run_id: 1 });

    await createImageRun({
      dataset_id: 5,
      version: 2,
      model: 'resnet18',
      params: { epochs: 3, pretrained: false },
      use_gpu: false
    });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/runs');
    expect(init.method).toBe('POST');
    expect(init.headers['Content-Type']).toBe('application/json');
    const body = JSON.parse(init.body);
    expect(body).toEqual({
      dataset_id: 5,
      version: 2,
      model: 'resnet18',
      params: { epochs: 3, pretrained: false },
      use_gpu: false,
      target: 'label'
    });
    expect(body).not.toHaveProperty('features');
  });

  it('maps a missing-weights error to its code and params', async () => {
    stubFetch(409, {
      code: 'training.pretrained_missing',
      params: { model: 'resnet18', command: 'python -m x' }
    });

    const error = await createImageRun({ dataset_id: 1, model: 'resnet18' }).catch(
      (e: unknown) => e
    );

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 409,
      code: 'training.pretrained_missing',
      params: { model: 'resnet18', command: 'python -m x' }
    });
  });

  it('reads the image data info only from image runs', () => {
    const info = { images_total: 10 };
    expect(isImageRun({ task: 'image_classification' })).toBe(true);
    expect(imageDataInfo({ task: 'image_classification', data_info: info })).toBe(info);
    expect(imageDataInfo({ task: 'classification', data_info: info })).toBeNull();
  });
});

describe('serving api for images', () => {
  it('sends the picture bytes as the raw body with its own content type', async () => {
    const fetchMock = stubFetch(200, { top: [], classes: 3, model: { run_id: 7, model_id: 'x' } });
    const file = new File(['abc'], 'a.png', { type: 'image/png' });

    await predictImage(7, file, 5);

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/models/7/predict-image?top_k=5');
    expect(init.method).toBe('POST');
    expect(init.headers['Content-Type']).toBe('image/png');
    expect(init.body).toBe(file);
  });

  it('defaults to the top 3 and falls back to an image content type', async () => {
    const fetchMock = stubFetch(200, {});

    await predictImage(7, new Blob(['abc']));

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/models/7/predict-image?top_k=3');
    expect(init.headers['Content-Type']).toBe('image/jpeg');
  });

  it('maps an unreadable picture to its code', async () => {
    stubFetch(422, { code: 'image.unreadable', params: {} });

    await expect(predictImage(7, new Blob(['x']))).rejects.toMatchObject({
      status: 422,
      code: 'image.unreadable'
    });
  });

  it('starts a batch over an image dataset without a probabilities flag', async () => {
    const fetchMock = stubFetch(202, { job_id: 9, dataset_id: 5, version: 1 });

    await startImagePrediction(7, { dataset_id: 5, format: 'csv' });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/models/7/predict-batch');
    expect(JSON.parse(init.body)).toEqual({ dataset_id: 5, format: 'csv' });
  });
});
