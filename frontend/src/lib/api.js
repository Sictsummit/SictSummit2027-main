import axios from "axios";
import { API } from "@/constants/event";

export const api = axios.create({ baseURL: API });

export const getEventConfig = () => api.get("/event").then((r) => r.data);

export const createRegistration = (data) =>
  api.post("/registrations", data).then((r) => r.data);

export const getRegistration = (id) =>
  api.get(`/registrations/${id}`).then((r) => r.data);

export const createCheckout = (id) =>
  api.post(`/registrations/${id}/checkout`).then((r) => r.data);

export const verifyPayment = (id, body) =>
  api.post(`/registrations/${id}/verify`, body).then((r) => r.data);

export const testPay = (id, outcome, method = null) =>
  api.post(`/registrations/${id}/test-pay`, { outcome, method }).then((r) => r.data);

export const initPresentationUpload = (data) =>
  api.post("/presentations/upload/init", data).then((r) => r.data);

export const uploadPresentationChunk = (uploadId, index, blob) =>
  api
    .put(`/presentations/upload/${uploadId}/chunks/${index}`, blob, {
      headers: { "Content-Type": "application/octet-stream" },
      timeout: 120000,
    })
    .then((r) => r.data);

export const submitPresentation = (data) =>
  api.post("/presentations", data).then((r) => r.data);
