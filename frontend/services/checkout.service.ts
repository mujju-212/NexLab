import { apiClient } from '@/services/api-client';

export interface CheckoutResponse {
  mode: 'gateway' | 'manual_request';
  provider: 'razorpay' | 'stripe' | 'manual';
  invoice_id: string;
  invoice_number: string;
  request_id: string;
  amount?: number;
  amount_paise?: number;
  amount_cents?: number;
  currency?: string;
  key_id?: string;
  notes?: Record<string, string>;
  message?: string;
}

export const checkoutService = {
  async startInstitutionCheckout(payload: {
    plan_key: string;
    billing_cycle?: 'monthly' | 'yearly';
    provider?: 'razorpay' | 'stripe';
  }): Promise<CheckoutResponse> {
    const { data } = await apiClient.post<CheckoutResponse>('/institution/billing/checkout', payload);
    return data;
  },

  async startIndividualCheckout(payload: {
    plan_key?: string;
    billing_cycle?: 'monthly' | 'yearly';
    provider?: 'razorpay' | 'stripe';
  }): Promise<CheckoutResponse> {
    const { data } = await apiClient.post<CheckoutResponse>('/platform-user/billing/checkout', payload);
    return data;
  },
};
