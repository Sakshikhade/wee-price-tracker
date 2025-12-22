#!/usr/bin/env node
import { App } from 'aws-cdk-lib';
import { WeeeTrackerStack } from '../lib/weee-tracker-stack';

const app = new App();

new WeeeTrackerStack(app, 'WeeeTrackerStack', {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
});

