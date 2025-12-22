import * as path from 'path';
import {
  Stack,
  StackProps,
  RemovalPolicy,
  Duration,
  aws_dynamodb as dynamodb,
  aws_lambda as lambda,
  CfnOutput,
} from 'aws-cdk-lib';
import { Construct } from 'constructs';
import {
  HttpApi,
  HttpMethod,
} from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';

export class WeeeTrackerStack extends Stack {
  constructor(scope: Construct, id: string, props?: StackProps) {
    super(scope, id, props);

    const table = new dynamodb.Table(this, 'WeeeItems', {
      tableName: 'WeeeItems',
      partitionKey: { name: 'PK', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'SK', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    table.addGlobalSecondaryIndex({
      indexName: 'GSI1_SearchZip',
      partitionKey: { name: 'search_zip', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'name_norm', type: dynamodb.AttributeType.STRING },
    });

    const backendCode = lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'backend'));
    const lambdaEnv = {
      WEEE_TABLE_NAME: table.tableName,
    };

    const ingestFunction = new lambda.Function(this, 'IngestScrapeFunction', {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.handlers.ingest_scrape.handler',
      code: backendCode,
      environment: lambdaEnv,
      description: 'Accept scraped product payloads and persist to DynamoDB',
      timeout: Duration.seconds(15),
    });

    const getProductsFunction = new lambda.Function(this, 'GetProductsFunction', {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.handlers.get_products.handler',
      code: backendCode,
      environment: lambdaEnv,
      description: 'List products for a search term + zip code',
      timeout: Duration.seconds(7),
    });

    const getProductHistoryFunction = new lambda.Function(this, 'GetProductHistoryFunction', {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.handlers.get_product_history.handler',
      code: backendCode,
      environment: lambdaEnv,
      description: 'Fetch product details and price history',
      timeout: Duration.seconds(10),
    });

    table.grantReadWriteData(ingestFunction);
    table.grantReadData(getProductsFunction);
    table.grantReadData(getProductHistoryFunction);

    const httpApi = new HttpApi(this, 'WeeeTrackerApi', {
      apiName: 'WeeeTrackerApi',
    });

    httpApi.addRoutes({
      path: '/ingest-scrape',
      methods: [HttpMethod.POST],
      integration: new HttpLambdaIntegration('IngestScrapeIntegration', ingestFunction),
    });

    httpApi.addRoutes({
      path: '/products',
      methods: [HttpMethod.GET],
      integration: new HttpLambdaIntegration('GetProductsIntegration', getProductsFunction),
    });

    httpApi.addRoutes({
      path: '/products/{product_key}/history',
      methods: [HttpMethod.GET],
      integration: new HttpLambdaIntegration('GetProductHistoryIntegration', getProductHistoryFunction),
    });

    new CfnOutput(this, 'ApiEndpoint', {
      value: httpApi.apiEndpoint,
    });
  }
}
