import { Stack, StackProps, Duration, CfnOutput } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as lambda from 'aws-cdk-lib/aws-lambda'; // 👈 runtime comes from here
import * as lambdaPython from '@aws-cdk/aws-lambda-python-alpha'; // 👈 PythonFunction comes from here
import * as apigateway from 'aws-cdk-lib/aws-apigateway';

export class InfraStack extends Stack {
  constructor(scope: Construct, id: string, props?: StackProps) {
    super(scope, id, props);

    const productsTable = new dynamodb.Table(this, 'WeeeProductsTable', {
      tableName: 'WeeeProducts',
      partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'sk', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
    });

    const apiLambda = new lambdaPython.PythonFunction(this, 'WeeeBackendHandler', {
      entry: 'lambda',
      index: 'handler.py',
      handler: 'lambda_handler',
      runtime: lambda.Runtime.PYTHON_3_11,   // 👈 use Runtime from aws-lambda
      timeout: Duration.seconds(10),
      environment: {
        PRODUCTS_TABLE_NAME: productsTable.tableName,
      },
    });

    productsTable.grantReadWriteData(apiLambda);

    const api = new apigateway.LambdaRestApi(this, 'WeeeApi', {
      handler: apiLambda,
      proxy: false,
    });

    const health = api.root.addResource('health');
    health.addMethod('GET');

    new CfnOutput(this, 'ApiUrl', {
      value: api.url,
    });
  }
}
